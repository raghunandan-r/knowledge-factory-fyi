-- Every covered recipient type: physicians + NPPs + teaching hospitals.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025';
