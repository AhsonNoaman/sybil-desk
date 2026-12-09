-- The answer key: what LayerZero actually excluded. Built into its own database
-- file (data/answer_key.duckdb), which the desk never opens. Only the eval reads
-- it, so nothing an analyst or an agent sees on the desk can have been shaped by it.
--
-- There are two lists and they share no address. Both are needed: the file the
-- source repository calls the "final sybil list" is only the second one.
--
--   initial_list  803,093 addresses LayerZero published on 18 May 2024, from its own
--                 analysis with Nansen and Chaos Labs, including self-reports.
--   bounty_list   151,784 addresses accepted through the public bounty, reported
--                 between 18 and 31 May 2024. One row per address, with the report
--                 it came from and the ZRO it had been allocated.

CREATE OR REPLACE TABLE initial_list AS
SELECT DISTINCT lower(ADDRESS) AS address
FROM read_csv(getvariable('raw_dir') || '/initial_list.csv', all_varchar = true)
ORDER BY address;

CREATE OR REPLACE TABLE bounty_list AS
SELECT
    lower(Address)                          AS address,
    "Commonwealth Report link"              AS report,
    lower("Reward Address1")                AS reporter,
    CAST("Timestamp" AS TIMESTAMPTZ)        AS flagged_at,
    CAST(Allocation AS DOUBLE)              AS zro_allocated
FROM read_csv(getvariable('raw_dir') || '/fcfs_list.csv', all_varchar = true)
ORDER BY address;
