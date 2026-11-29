-- Novo Nordisk = every making-payment ID ref.manufacturer_family puts in the family for PY2025.
-- Records = rows to physicians; physicians = distinct Covered_Recipient_Profile_ID.
SELECT count(*) AS records, count(DISTINCT g.covered_recipient_profile_id) AS distinct_physicians
FROM bronze.op_general AS g
JOIN ref.manufacturer_family AS f
  ON f.making_payment_id = g.applicable_manufacturer_or_applicable_gpo_making_payment_id
WHERE g.program_year = '2025'
  AND g.covered_recipient_type = 'Covered Recipient Physician'
  AND f.family = 'Novo Nordisk'
  AND 2025 BETWEEN coalesce(f.from_year, 0) AND coalesce(f.to_year, 9999);
