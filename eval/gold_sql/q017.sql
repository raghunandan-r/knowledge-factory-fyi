-- Physicians (by profile ID) with 2+ distinct non-empty Covered_Recipient_Specialty_1 strings
-- across their PY2025 general records.
SELECT count(*) AS count
FROM (
    SELECT covered_recipient_profile_id
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
      AND nullif(trim(covered_recipient_specialty_1), '') IS NOT NULL
    GROUP BY covered_recipient_profile_id
    HAVING count(DISTINCT covered_recipient_specialty_1) >= 2
);
