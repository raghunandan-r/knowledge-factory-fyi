-- Generated from eval/templates.yaml (t10) by make templates; don't edit.
-- Dispute flag in the current publication, all recipient types.
SELECT count(*) AS records,
       sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_research
WHERE program_year = '2025'
  AND dispute_status_for_publication = 'Yes';
