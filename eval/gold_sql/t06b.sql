-- Generated from eval/templates.yaml (t06) by make templates; don't edit.
-- Family membership as of December 31 of the program year (from_year/to_year).
SELECT sum(g.total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general AS g
JOIN ref.manufacturer_family AS f
  ON f.making_payment_id = g.applicable_manufacturer_or_applicable_gpo_making_payment_id
WHERE g.program_year = '2024'
  AND g.covered_recipient_type = 'Covered Recipient Physician'
  AND f.family = 'Boston Scientific'
  AND 2024 BETWEEN coalesce(f.from_year, 2024) AND coalesce(f.to_year, 2024);
