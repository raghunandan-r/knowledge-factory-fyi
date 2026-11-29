-- Generated from eval/templates.yaml (t05) by make templates; don't edit.
-- General + research for one making-payment ID (ownership excluded).
SELECT sum(amt) AS usd
FROM (
    SELECT total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt
    FROM bronze.op_general
    WHERE program_year = '2024'
      AND applicable_manufacturer_or_applicable_gpo_making_payment_id = '100000000203'
    UNION ALL
    SELECT total_amount_of_payment_usdollars::DECIMAL(18, 2)
    FROM bronze.op_research
    WHERE program_year = '2024'
      AND applicable_manufacturer_or_applicable_gpo_making_payment_id = '100000000203'
);
