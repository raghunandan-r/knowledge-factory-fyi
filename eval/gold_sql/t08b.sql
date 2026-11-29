-- Generated from eval/templates.yaml (t08) by make templates; don't edit.
-- Distinct profile IDs with any PY record whose first primary type is the profession.
SELECT count(DISTINCT covered_recipient_profile_id) AS count
FROM bronze.op_general
WHERE program_year = '2023'
  AND covered_recipient_primary_type_1 = 'Certified Registered Nurse Anesthetist';
