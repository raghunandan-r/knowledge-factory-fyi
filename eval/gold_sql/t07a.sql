-- Generated from eval/templates.yaml (t07) by make templates; don't edit.
-- NPP dollars / (physician + NPP dollars); teaching hospitals excluded.
SELECT 100 * sum(amt) FILTER (
           WHERE covered_recipient_type = 'Covered Recipient Non-Physician Practitioner')
       / sum(amt) AS percent
FROM (
    SELECT covered_recipient_type,
           total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt
    FROM bronze.op_general
    WHERE program_year = '2023'
      AND nature_of_payment_or_transfer_of_value = 'Education'
      AND covered_recipient_type IN ('Covered Recipient Physician',
                                     'Covered Recipient Non-Physician Practitioner')
);
