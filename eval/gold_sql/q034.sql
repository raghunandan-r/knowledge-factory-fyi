-- Physician profile IDs with more than 10 distinct making-payment IDs in PY2025 general.
SELECT count(*) AS count
FROM (
    SELECT covered_recipient_profile_id
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
    GROUP BY covered_recipient_profile_id
    HAVING count(DISTINCT applicable_manufacturer_or_applicable_gpo_making_payment_id) > 10
);
