-- California state row of the by-geography file vs the sum of CA per-prescriber rows, Trulicity,
-- 2024 (per-prescriber rows under 11 claims are suppressed).
WITH state AS (
    SELECT sum(tot_clms::BIGINT) AS n
    FROM bronze.partd_geo_drug
    WHERE _data_year = '2024' AND prscrbr_geo_lvl = 'State' AND prscrbr_geo_desc = 'California'
      AND brnd_name = 'Trulicity'
),
prescriber AS (
    SELECT sum(tot_clms::BIGINT) AS n
    FROM bronze.partd_prescriber_drug
    WHERE _data_year = '2024' AND prscrbr_state_abrvtn = 'CA' AND brnd_name = 'Trulicity'
)
SELECT state.n AS state_claims, prescriber.n AS prescriber_claims, state.n - prescriber.n AS missing
FROM state, prescriber;
