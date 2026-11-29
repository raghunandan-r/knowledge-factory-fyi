-- Union of non-empty Teaching_Hospital_ID across the general and research files, PY2025.
SELECT count(*) AS count
FROM (
    SELECT teaching_hospital_id FROM bronze.op_general WHERE program_year = '2025'
    UNION
    SELECT teaching_hospital_id FROM bronze.op_research WHERE program_year = '2025'
)
WHERE nullif(trim(teaching_hospital_id), '') IS NOT NULL;
