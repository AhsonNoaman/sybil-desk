-- Layer 1: the source files, exactly as downloaded.
--
-- These are views, not tables: nothing is copied and nothing is edited. Every
-- later table is built from them, so any number on the desk traces back to a line
-- in a file whose SHA-256 is pinned in docs/data.md. They are TEMP views, so the
-- finished database does not depend on data/raw still being there.
--
-- Everything is read as text. Types are decided once, deliberately, in 02.

-- One row per Ethereum address that sent a LayerZero message from Ethereum before
-- the snapshot. Exported in five files of 100,000 addresses.
CREATE OR REPLACE TEMP VIEW raw_activity AS
SELECT * REPLACE (parse_filename(filename) AS filename)
FROM read_csv(getvariable('raw_dir') || '/l0_features_*.csv',
              all_varchar = true, null_padding = true, filename = true);

-- The first transfer of ETH into each address, and who sent it.
CREATE OR REPLACE TEMP VIEW raw_funding AS
SELECT *
FROM read_csv(getvariable('raw_dir') || '/20241114_1633_layer0_provision_network_000000000000.csv',
              all_varchar = true);

-- Addresses known to belong to exchanges, DEXes and bridges, from four lists.
CREATE OR REPLACE TEMP VIEW raw_dune_cex AS
SELECT * FROM read_csv(getvariable('raw_dir') || '/cex_evms_addresses_current_9f61b0dd2.csv',
                       all_varchar = true);

CREATE OR REPLACE TEMP VIEW raw_dune_dex AS
SELECT * FROM read_csv(getvariable('raw_dir') || '/dex_ethereum_addresses_current_d2ae74352.csv',
                       all_varchar = true);

CREATE OR REPLACE TEMP VIEW raw_dune_bridges AS
SELECT * FROM read_csv(getvariable('raw_dir') || '/bridges_ethereum_current_9f61b0dd2.csv',
                       all_varchar = true);

CREATE OR REPLACE TEMP VIEW raw_hildobby_cex AS
SELECT * FROM read_csv(getvariable('raw_dir') || '/All_Known_EVM_CEX_Addresses.2024-10-13.csv',
                       all_varchar = true);

CREATE OR REPLACE TEMP VIEW raw_etherscan_tags AS
SELECT * FROM read_csv(getvariable('raw_dir') || '/service_labels.csv', all_varchar = true);
