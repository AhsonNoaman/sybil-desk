-- One row per address that sent at least one wallet its first ETH before the
-- snapshot, with how many wallets it funded and whether it is a known service.

CREATE OR REPLACE TABLE funder AS
SELECT
    w.funder                    AS address,
    count(*)                    AS wallets_funded,
    min(w.funded_at)            AS first_funded_at,
    max(w.funded_at)            AS last_funded_at,
    s.address IS NOT NULL       AS is_service,
    s.name                      AS service_name,
    s.kind                      AS service_kind,
    -- A funder can itself be a LayerZero wallet: farms are often funded in chains.
    EXISTS (SELECT 1 FROM wallet AS self WHERE self.address = w.funder) AS is_wallet
FROM wallet AS w
LEFT JOIN service AS s ON s.address = w.funder
WHERE w.funder IS NOT NULL
GROUP BY w.funder, s.address, s.name, s.kind
ORDER BY address;
