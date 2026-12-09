-- Evidence. A signal is one observation about a cluster that one person running
-- many wallets tends to leave behind and a group of unrelated people does not.
-- There are three, in two families:
--
--   funding_burst   funding    most of the wallets were first funded within one hour
--   same_amount     funding    most of the wallets were sent the identical first amount
--   activity_sync   behaviour  most of the wallets started using LayerZero within one day
--
-- The families matter more than the signals. Two funding signals are two views of
-- the same transfers, so they do not corroborate each other. A funding signal and a
-- behaviour signal are two different things the operator did. The exclude action
-- requires one of each (see DECISIONS.md, D9, for the measurement behind that rule).
--
-- Each signal keeps the exact wallets inside it (`signal_member`), so the evidence
-- can be re-checked when an analyst carves wallets out of a cluster.

-- The busiest one-hour window of first fundings in each cluster.
CREATE OR REPLACE TEMP TABLE best_burst AS
WITH windows AS (
    -- For every wallet: how many of its cluster's wallets were first funded in the
    -- hour that starts at its own funding.
    SELECT
        m.cluster_id,
        w.funded_at AS window_start,
        count(*) OVER (
            PARTITION BY m.cluster_id
            ORDER BY w.funded_at
            RANGE BETWEEN CURRENT ROW AND getvariable('burst_window') FOLLOWING
        ) AS inside
    FROM cluster_member AS m
    JOIN wallet AS w USING (address)
)
SELECT cluster_id, window_start, window_start + getvariable('burst_window') AS window_end, inside
FROM windows
-- The busiest window wins; on a tie, the earliest, so every build picks the same one.
QUALIFY row_number() OVER (PARTITION BY cluster_id ORDER BY inside DESC, window_start) = 1;

-- The most common first-funding amount in each cluster, compared exactly in wei.
CREATE OR REPLACE TEMP TABLE best_amount AS
SELECT m.cluster_id, w.amount_wei, count(*) AS inside
FROM cluster_member AS m
JOIN wallet AS w USING (address)
GROUP BY m.cluster_id, w.amount_wei
QUALIFY row_number() OVER (PARTITION BY m.cluster_id ORDER BY count(*) DESC, w.amount_wei) = 1;

-- The busiest 24-hour window of first LayerZero messages in each cluster.
CREATE OR REPLACE TEMP TABLE best_sync AS
WITH windows AS (
    SELECT
        m.cluster_id,
        w.first_layerzero_at AS window_start,
        count(*) OVER (
            PARTITION BY m.cluster_id
            ORDER BY w.first_layerzero_at
            RANGE BETWEEN CURRENT ROW AND getvariable('sync_window') FOLLOWING
        ) AS inside
    FROM cluster_member AS m
    JOIN wallet AS w USING (address)
    WHERE w.first_layerzero_at IS NOT NULL
)
SELECT cluster_id, window_start, window_start + getvariable('sync_window') AS window_end, inside
FROM windows
QUALIFY row_number() OVER (PARTITION BY cluster_id ORDER BY inside DESC, window_start) = 1;

-- Which wallets are inside each signal.
CREATE OR REPLACE TABLE signal_member AS
SELECT b.cluster_id || ':funding_burst' AS signal_id, m.address
FROM best_burst AS b
JOIN cluster_member AS m USING (cluster_id)
JOIN wallet AS w USING (address)
WHERE w.funded_at BETWEEN b.window_start AND b.window_end
UNION ALL
SELECT a.cluster_id || ':same_amount', m.address
FROM best_amount AS a
JOIN cluster_member AS m USING (cluster_id)
JOIN wallet AS w USING (address)
WHERE w.amount_wei = a.amount_wei
UNION ALL
SELECT s.cluster_id || ':activity_sync', m.address
FROM best_sync AS s
JOIN cluster_member AS m USING (cluster_id)
JOIN wallet AS w USING (address)
WHERE w.first_layerzero_at BETWEEN s.window_start AND s.window_end
ORDER BY signal_id, address;

-- One row per (cluster, signal), whether it fired or not. A signal that did not
-- fire is still evidence the analyst should see: it says what was checked.
CREATE OR REPLACE TABLE signal AS
WITH observed AS (
    SELECT b.cluster_id, 'funding_burst' AS kind, 'funding' AS family, b.inside,
           b.window_start, b.window_end, CAST(NULL AS HUGEINT) AS amount_wei
    FROM best_burst AS b
    UNION ALL
    SELECT a.cluster_id, 'same_amount', 'funding', a.inside,
           NULL, NULL, a.amount_wei
    FROM best_amount AS a
    UNION ALL
    SELECT s.cluster_id, 'activity_sync', 'behaviour', s.inside,
           s.window_start, s.window_end, NULL
    FROM best_sync AS s
)
SELECT
    o.cluster_id || ':' || o.kind                  AS signal_id,
    o.cluster_id,
    o.kind,
    o.family,
    o.inside                                       AS wallets_inside,
    c.wallets                                      AS cluster_wallets,
    o.inside / c.wallets                           AS strength,
    o.inside / c.wallets >= getvariable('evidence_threshold') AS fired,
    o.window_start,
    o.window_end,
    o.amount_wei,
    CASE o.kind
        WHEN 'funding_burst' THEN format(
            '{} of {} wallets were first funded within one hour, starting {} UTC.',
            o.inside, c.wallets, strftime(o.window_start, '%Y-%m-%d %H:%M'))
        WHEN 'same_amount' THEN format(
            '{} of {} wallets were sent exactly {} ETH as their first funding.',
            o.inside, c.wallets,
            rtrim(rtrim(printf('%.9f', CAST(o.amount_wei AS DOUBLE) / 1e18), '0'), '.'))
        WHEN 'activity_sync' THEN format(
            '{} of {} wallets sent their first LayerZero message within one day, starting {} UTC.',
            o.inside, c.wallets, strftime(o.window_start, '%Y-%m-%d %H:%M'))
    END                                            AS detail
FROM observed AS o
JOIN cluster AS c USING (cluster_id)
ORDER BY signal_id;
