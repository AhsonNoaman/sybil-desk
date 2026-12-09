-- One row per wallet: every address in the export of LayerZero users (addresses
-- that sent a LayerZero message before the snapshot), with who sent it its first
-- ETH on Ethereum and when it first used LayerZero. The two need not be in that
-- order: a wallet can use LayerZero from another chain before it is ever funded
-- on Ethereum (docs/data.md).
--
-- The grain is one row per address. Every join below is checked against that:
-- a join that silently duplicated wallets would inflate every number downstream.

CREATE OR REPLACE TABLE wallet AS
WITH activity AS (
    -- The export has three known defects, each handled here rather than ignored:
    -- each file ends with a stray byte-order mark that reads as an empty row; one
    -- address sits on both sides of the boundary between the first two files; and
    -- the first row is the burn address, which nobody controls.
    SELECT
        lower(ADDR)                                        AS address,
        CAST(CAST(N_L0_TXS AS DOUBLE) AS INTEGER)           AS layerzero_messages,
        CAST(CAST(N_L0_SOURCE_CHAINS AS DOUBLE) AS INTEGER) AS source_chains,
        CAST(CAST(N_L0_DEST_CHAINS AS DOUBLE) AS INTEGER)   AS destination_chains,
        CAST(CAST(N_L0_PROJECTS AS DOUBLE) AS INTEGER)      AS projects,
        -- Unix seconds, UTC. Stored without a zone; every time in this database is UTC.
        epoch_ms(CAST(CAST(EARLIEST_L0_TX_TIME AS DOUBLE) AS BIGINT) * 1000) AS first_layerzero_at,
        epoch_ms(CAST(CAST(LATEST_L0_TX_TIME AS DOUBLE) AS BIGINT) * 1000)   AS last_layerzero_at
    FROM raw_activity
    WHERE ADDR LIKE '0x%'
      AND length(ADDR) = 42
      AND lower(ADDR) <> '0x0000000000000000000000000000000000000000'
    -- Keep the first copy of the boundary address, by file then by value, so the
    -- choice is the same on every build.
    QUALIFY row_number() OVER (PARTITION BY lower(ADDR) ORDER BY filename, ADDR) = 1
),
first_funding AS (
    -- The source keeps one first funding per address, so this is already one row
    -- per address. Amounts are compared exactly, in wei, never as floating point.
    SELECT
        lower(activated_address)                AS address,
        nullif(lower(gas_provider), '')         AS funder,
        CAST(gas_provision_amount AS HUGEINT)   AS amount_wei,
        strptime(replace(first_gas_provision_time, ' UTC', ''), '%Y-%m-%d %H:%M:%S') AS funded_at,
        nullif(tx_hash, '')                     AS funding_tx
    FROM raw_funding
)
SELECT
    a.address,
    -- A wallet only gets a funder when that funding is usable evidence. Where it is
    -- not, the reason is recorded instead of a guess.
    CASE WHEN f.funder IS NOT NULL AND f.funded_at < getvariable('snapshot')
         THEN f.funder END                                          AS funder,
    CASE WHEN f.address IS NULL                      THEN 'no_record'
         WHEN f.funder IS NULL                       THEN 'no_sender'
         WHEN f.funded_at >= getvariable('snapshot') THEN 'after_snapshot'
         ELSE 'funded' END                                          AS funding_status,
    f.funded_at,
    f.amount_wei,
    CAST(f.amount_wei AS DOUBLE) / 1e18                             AS amount_eth,
    f.funding_tx,
    a.first_layerzero_at,
    a.last_layerzero_at,
    a.layerzero_messages,
    a.source_chains,
    a.destination_chains,
    a.projects
FROM activity AS a
LEFT JOIN first_funding AS f USING (address)
ORDER BY a.address;
