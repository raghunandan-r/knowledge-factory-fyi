-- Per program year: physician general dollars / distinct paid physicians (by profile ID).
SELECT program_year::INTEGER AS program_year,
       sum(total_amount_of_payment_usdollars::DECIMAL(18, 2))
         / count(DISTINCT covered_recipient_profile_id) AS usd
FROM bronze.op_general
WHERE program_year IN ('2023', '2024', '2025')
  AND covered_recipient_type = 'Covered Recipient Physician'
GROUP BY 1
ORDER BY 1;
