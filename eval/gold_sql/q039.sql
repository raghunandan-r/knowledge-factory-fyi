-- Physicians' general payments with Date_of_Payment in 2025-10-01..2025-12-31 (any program year).
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE covered_recipient_type = 'Covered Recipient Physician'
  AND strptime(date_of_payment, '%m/%d/%Y') BETWEEN DATE '2025-10-01' AND DATE '2025-12-31';
