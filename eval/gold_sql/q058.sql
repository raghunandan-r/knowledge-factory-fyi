-- Physician records with Third_Party_Payment_Recipient_Indicator 'Entity', including the
-- physician's own company (Third_Party_Equals_Covered_Recipient 'Yes'). Company = making-payment ID.
WITH tp AS (
    SELECT applicable_manufacturer_or_applicable_gpo_making_payment_id AS id,
           applicable_manufacturer_or_applicable_gpo_making_payment_name AS name,
           total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
      AND third_party_payment_recipient_indicator = 'Entity'
),
by_id AS (
    SELECT id, list(DISTINCT name ORDER BY name) AS names, sum(amt) AS id_usd FROM tp GROUP BY id
)
SELECT (SELECT sum(amt) FROM tp) AS usd, names AS top_company, id_usd AS top_usd
FROM by_id
ORDER BY id_usd DESC
LIMIT 1;
