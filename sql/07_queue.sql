-- The order an analyst works in.
--
-- Clusters with both families of evidence first, then one family, then none.
-- Within a band, the largest first, because more wallets means more of the airdrop
-- at stake. Ties are broken by id so the queue never reshuffles between builds.
--
-- A cluster with no evidence stays in the queue rather than being dropped: the
-- analyst can still open it and clear it, and hiding it would make the desk look
-- more certain than it is.

CREATE OR REPLACE TABLE queue AS
WITH evidence AS (
    SELECT
        cluster_id,
        bool_or(fired AND family = 'funding')            AS funding_evidence,
        bool_or(fired AND family = 'behaviour')          AS behaviour_evidence,
        count(DISTINCT family) FILTER (WHERE fired)      AS families
    FROM signal
    GROUP BY cluster_id
)
SELECT
    row_number() OVER (ORDER BY e.families DESC, c.wallets DESC, c.cluster_id) AS review_rank,
    c.cluster_id,
    c.wallets,
    e.funding_evidence,
    e.behaviour_evidence,
    e.families
FROM cluster AS c
JOIN evidence AS e USING (cluster_id)
ORDER BY review_rank;
