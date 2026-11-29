-- Distinct physicians with a PY2024 record whose Specialty_1 is under
-- 'Allopathic & Osteopathic Physicians|Dermatology' and whose Recipient_State is 'TX' (same record).
SELECT count(DISTINCT covered_recipient_profile_id) AS count
FROM bronze.op_general
WHERE program_year = '2024' AND covered_recipient_type = 'Covered Recipient Physician'
  AND recipient_state = 'TX'
  AND (covered_recipient_specialty_1 = 'Allopathic & Osteopathic Physicians|Dermatology'
       OR covered_recipient_specialty_1 LIKE 'Allopathic & Osteopathic Physicians|Dermatology|%');
