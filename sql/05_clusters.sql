-- A cluster is a claim: "these wallets are one operator". It is not a fact, which
-- is why it is its own table with its own id, and why an analyst can carve wallets
-- out of it.
--
-- The only basis for a claim here is the one link this data has: the wallets got
-- their first ETH from the same address, that address is not a known service, and
-- there are at least `min_cluster_wallets` of them. Whether the claim is worth
-- acting on is decided by the evidence in 06, not by the grouping.

CREATE OR REPLACE TABLE cluster AS
SELECT
    -- Built from the funder's address, so the id is stable across rebuilds and
    -- anyone can trace a cluster back to the address it is anchored on.
    'cl_' || substr(address, 3, 10)  AS cluster_id,
    address                          AS funder,
    wallets_funded                   AS wallets,
    first_funded_at,
    last_funded_at
FROM funder
WHERE NOT is_service
  AND wallets_funded >= getvariable('min_cluster_wallets')
ORDER BY cluster_id;

CREATE OR REPLACE TABLE cluster_member AS
SELECT c.cluster_id, w.address
FROM cluster AS c
JOIN wallet AS w ON w.funder = c.funder
ORDER BY c.cluster_id, w.address;
