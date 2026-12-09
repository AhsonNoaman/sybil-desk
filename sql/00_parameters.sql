-- The desk's rules, as numbers. Every threshold the pipeline uses is set here and
-- nowhere else, and the desk page shows the `parameter` table to the analyst, so
-- the reasoning behind a flag is never hidden inside the code.
--
-- To run the pipeline by hand from the repository root:
--   duckdb data/desk.duckdb
--   SET VARIABLE raw_dir = 'data/raw';
--   .read sql/00_parameters.sql      (then 01, 02, ... in order)

-- LayerZero's eligibility snapshot was taken at the end of 1 May 2024, UTC.
-- Anything that happened after it cannot be evidence about who farmed the airdrop.
SET VARIABLE snapshot = TIMESTAMP '2024-05-02 00:00:00';

-- A group smaller than this is as likely to be a household as a farm, and it is
-- not worth an analyst's review slot.
SET VARIABLE min_cluster_wallets = 10;

-- A signal fires when at least this share of a cluster's wallets sits inside it.
SET VARIABLE evidence_threshold = 0.5;

-- How tight a burst of first fundings has to be, and how tight a start of activity.
SET VARIABLE burst_window = INTERVAL 60 MINUTE;
SET VARIABLE sync_window = INTERVAL 24 HOUR;

CREATE OR REPLACE TABLE parameter AS
SELECT * FROM (VALUES
    ('snapshot', '2024-05-01 23:59:59 UTC',
     'LayerZero''s eligibility snapshot. Funding after it is not evidence about the airdrop.'),
    ('min_cluster_wallets', '10',
     'Smaller groups are as likely to be a household as a farm.'),
    ('evidence_threshold', '0.5',
     'A signal fires when at least half of a cluster''s wallets are inside it.'),
    ('burst_window', '60 minutes',
     'First fundings this close together look scripted, not social.'),
    ('sync_window', '24 hours',
     'Wallets whose LayerZero activity starts within a day of each other move together.'),
    ('families_to_exclude', '2',
     'Excluding a cluster needs a fired signal from both families: funding and behaviour.')
) AS t(name, value, why);
