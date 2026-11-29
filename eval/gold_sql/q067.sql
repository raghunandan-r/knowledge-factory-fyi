-- Sum general payments per physician profile ID across PY2023-2025 (NPI can be blank), then
-- count physicians at $1,000,000 or more.
SELECT count(*) AS count
FROM (
    SELECT covered_recipient_profile_id
    FROM bronze.op_general
    WHERE program_year IN ('2023', '2024', '2025')
      AND covered_recipient_type = 'Covered Recipient Physician'
    GROUP BY covered_recipient_profile_id
    HAVING sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) >= 1000000
);
