-- Speaker = q051's nature (non-CME faculty/speaker), physicians only. Companies (making-payment ID)
-- with sum(Number_of_Payments_Included) >= 500; median over records of amount / payments.
-- Any name the ID reported under is accepted.
WITH speaker AS (
    SELECT applicable_manufacturer_or_applicable_gpo_making_payment_id AS id,
           applicable_manufacturer_or_applicable_gpo_making_payment_name AS name,
           total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt,
           number_of_payments_included_in_total_amount::BIGINT AS n
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
      AND nature_of_payment_or_transfer_of_value = 'Compensation for services other than consulting, including serving as faculty or as a speaker at a venue other than a continuing education program'
)
SELECT list(DISTINCT name ORDER BY name) AS company, median(amt / n) AS usd
FROM speaker
GROUP BY id
HAVING sum(n) >= 500
ORDER BY usd DESC
LIMIT 5;
