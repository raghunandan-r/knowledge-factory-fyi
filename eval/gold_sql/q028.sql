-- Preclinical_Research_Indicator = 'Yes' dollars over all PY2024 research dollars, every
-- recipient type (including non-covered entities).
SELECT 100 * sum(amt) FILTER (WHERE preclinical_research_indicator = 'Yes') / sum(amt) AS percent
FROM (
    SELECT total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt, preclinical_research_indicator
    FROM bronze.op_research
    WHERE program_year = '2024'
);
