-- Addresses that belong to a shared service: an exchange, a DEX, a bridge.
--
-- This table exists to stop the most expensive mistake the desk could make. When
-- an exchange sends a thousand wallets their first ETH, that is a thousand
-- customers making withdrawals, not one person running a farm. Without this table
-- the largest "clusters" would all be exchanges.

CREATE OR REPLACE TABLE service AS
WITH labels AS (
    SELECT lower(address) AS address, name, 'exchange' AS kind, 'Dune Spellbook' AS source
    FROM raw_dune_cex
    UNION ALL
    SELECT lower(address), name, 'dex', 'Dune Spellbook'
    FROM raw_dune_dex
    UNION ALL
    SELECT lower(address), name, 'bridge', 'Dune Spellbook'
    FROM raw_dune_bridges
    UNION ALL
    SELECT lower(address), cex_name, 'exchange', 'hildobby'
    FROM raw_hildobby_cex
    UNION ALL
    -- Etherscan name tags, looked up by the dataset's authors for every funder of 50
    -- or more users that no public list covers. Only tags that identify a shared
    -- service count; a personal name or an exchange deposit address (one customer's
    -- account) does not.
    SELECT lower(address),
           name_tag,
           CASE entity_type
               WHEN 'exchange_hot_wallet' THEN 'exchange'
               WHEN 'bridge_or_relayer'   THEN 'bridge'
               WHEN 'protocol_contract'   THEN 'protocol'
               ELSE 'service'
           END,
           'Etherscan tag'
    FROM raw_etherscan_tags
    WHERE labeled = 'True'
)
-- An address on more than one list keeps one row. min() rather than any_value()
-- so the name chosen is the same on every build.
SELECT
    address,
    min(name)                                          AS name,
    min(kind)                                          AS kind,
    string_agg(DISTINCT source, ', ' ORDER BY source)  AS sources
FROM labels
WHERE address LIKE '0x%' AND length(address) = 42
GROUP BY address
ORDER BY address;
