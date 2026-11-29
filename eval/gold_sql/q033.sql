-- Intuitive Surgical = its family IDs for PY2025; sum per physician profile ID, then report the
-- top physician's NPI ('' if blank).
SELECT coalesce(max(nullif(trim(g.covered_recipient_npi), '')), '') AS npi,
       sum(g.total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general AS g
JOIN ref.manufacturer_family AS f
  ON f.making_payment_id = g.applicable_manufacturer_or_applicable_gpo_making_payment_id
WHERE g.program_year = '2025' AND g.covered_recipient_type = 'Covered Recipient Physician'
  AND f.family = 'Intuitive Surgical'
  AND coalesce(f.from_year, 0) <= 2025 AND 2025 <= coalesce(f.to_year, 9999)
GROUP BY g.covered_recipient_profile_id
ORDER BY usd DESC
LIMIT 1;
