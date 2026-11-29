-- Generated from eval/templates.yaml (t02) by make templates; don't edit.
-- Median of per-person totals (by profile ID), not of records.
WITH per_person AS (
    SELECT covered_recipient_profile_id,
           sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS total
    FROM bronze.op_general
    WHERE program_year = '2024'
      AND covered_recipient_type = 'Covered Recipient Non-Physician Practitioner'
    GROUP BY 1
)
SELECT round(median(total), 2) AS usd FROM per_person;
