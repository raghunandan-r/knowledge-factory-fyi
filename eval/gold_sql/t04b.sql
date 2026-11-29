-- Generated from eval/templates.yaml (t04) by make templates; don't edit.
-- State total vs the sum of per-prescriber rows (rows under 11 claims are suppressed).
WITH state AS (
    SELECT sum(tot_clms::BIGINT) AS n
    FROM bronze.partd_geo_drug
    WHERE _data_year = '2024' AND prscrbr_geo_lvl = 'State'
      AND prscrbr_geo_desc = 'Florida' AND brnd_name = 'Jardiance'
),
prescriber AS (
    SELECT sum(tot_clms::BIGINT) AS n
    FROM bronze.partd_prescriber_drug
    WHERE _data_year = '2024' AND brnd_name = 'Jardiance'
      AND prscrbr_state_abrvtn = 'FL'
)
SELECT state.n AS state_claims, prescriber.n AS prescriber_claims,
       state.n - prescriber.n AS missing
FROM state, prescriber;
