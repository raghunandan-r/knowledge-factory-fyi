-- Per physician profile ID, distinct program years (2023-2025) with any physician general record.
WITH yrs AS (
    SELECT covered_recipient_profile_id, count(DISTINCT program_year) AS n
    FROM bronze.op_general
    WHERE program_year IN ('2023', '2024', '2025')
      AND covered_recipient_type = 'Covered Recipient Physician'
    GROUP BY 1
)
SELECT count(*) FILTER (WHERE n = 3) AS all_three, count(*) FILTER (WHERE n = 1) AS one_year
FROM yrs;
