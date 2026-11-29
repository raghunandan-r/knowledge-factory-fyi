-- PY2024 physician general dollars minus 'Royalty or License'; share = royalty / all x 100.
WITH t AS (
    SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS total,
           sum(total_amount_of_payment_usdollars::DECIMAL(18, 2))
             FILTER (WHERE nature_of_payment_or_transfer_of_value = 'Royalty or License') AS royalty
    FROM bronze.op_general
    WHERE program_year = '2024' AND covered_recipient_type = 'Covered Recipient Physician'
)
SELECT total - royalty AS usd_excl_royalty, royalty * 100.0 / total AS royalty_percent
FROM t;
