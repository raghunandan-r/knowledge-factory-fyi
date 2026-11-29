-- PY2024 general dollars, all recipient types, on records with Change_Type 'CHANGED'.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2024' AND change_type = 'CHANGED';
