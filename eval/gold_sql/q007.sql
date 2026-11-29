-- PY2024 general records, all recipient types, by Change_Type in the current publication:
-- changed = 'CHANGED'; new = 'NEW' + 'ADD' (both first published in this release).
SELECT count(*) FILTER (WHERE change_type = 'CHANGED') AS changed,
       count(*) FILTER (WHERE change_type IN ('NEW', 'ADD')) AS new
FROM bronze.op_general
WHERE program_year = '2024';
