-- Distinct Date_of_Payment per physician profile ID in PY2025 (not records or bundled payments);
-- count physicians with 100 or more.
SELECT count(*) AS count
FROM (
    SELECT covered_recipient_profile_id
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
    GROUP BY covered_recipient_profile_id
    HAVING count(DISTINCT date_of_payment) >= 100
);
