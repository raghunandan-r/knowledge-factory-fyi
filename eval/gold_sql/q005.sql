-- Distinct NPP profile IDs whose primary type is 'Nurse Practitioner', PY2025.
SELECT count(DISTINCT covered_recipient_profile_id) AS count
FROM bronze.op_general
WHERE program_year = '2025'
  AND covered_recipient_type = 'Covered Recipient Non-Physician Practitioner'
  AND covered_recipient_primary_type_1 = 'Nurse Practitioner';
