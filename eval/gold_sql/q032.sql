-- Each company = its family in ref.manufacturer_family for PY2025; Merck = family 'Merck & Co.'
-- (Merck Sharp & Dohme). Accepted names: the question's name, the family, and every name its
-- paying IDs carry in the seed or in the data.
WITH fam AS (
    SELECT making_payment_id, making_payment_name, family
    FROM ref.manufacturer_family
    WHERE family IN ('AbbVie', 'Pfizer', 'Eli Lilly', 'Novo Nordisk', 'Merck & Co.')
      AND coalesce(from_year, 0) <= 2025 AND 2025 <= coalesce(to_year, 9999)
)
SELECT list_sort(list_distinct(list_concat(
           [f.family], CASE WHEN f.family = 'Merck & Co.' THEN ['Merck'] ELSE [] END,
           list(DISTINCT f.making_payment_name),
           list(DISTINCT g.applicable_manufacturer_or_applicable_gpo_making_payment_name)))) AS company,
       sum(g.total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general AS g
JOIN fam AS f ON f.making_payment_id = g.applicable_manufacturer_or_applicable_gpo_making_payment_id
WHERE g.program_year = '2025' AND g.covered_recipient_type = 'Covered Recipient Physician'
GROUP BY f.family
ORDER BY usd DESC;
