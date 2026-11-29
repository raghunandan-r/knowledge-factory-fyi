-- Distinct physicians with a PY2025 record whose last name is 'SMITH' after trim and upper-casing;
-- hyphenated and compound names (Smith-Jones, Goldsmith) don't count.
SELECT count(DISTINCT covered_recipient_profile_id) AS count
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND upper(trim(covered_recipient_last_name)) = 'SMITH';
