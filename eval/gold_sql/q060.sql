-- 2024 Part D Ozempic prescribers (rows exist only for 11+ claims), split by whether the NPI is
-- on any PY2024 general record (any recipient type, since NPs prescribe too) from the Novo
-- Nordisk family with Ozempic in slots 1-5. Group labels accept common phrasings.
WITH paid AS (
    SELECT DISTINCT g.covered_recipient_npi AS npi
    FROM bronze.op_general AS g
    JOIN ref.manufacturer_family AS f
      ON f.making_payment_id = g.applicable_manufacturer_or_applicable_gpo_making_payment_id
    WHERE g.program_year = '2024'
      AND f.family = 'Novo Nordisk'
      AND 2024 BETWEEN coalesce(f.from_year, 0) AND coalesce(f.to_year, 9999)
      AND nullif(trim(g.covered_recipient_npi), '') IS NOT NULL
      AND list_has(
          [upper(trim(g.name_of_drug_or_biological_or_device_or_medical_supply_1)),
           upper(trim(g.name_of_drug_or_biological_or_device_or_medical_supply_2)),
           upper(trim(g.name_of_drug_or_biological_or_device_or_medical_supply_3)),
           upper(trim(g.name_of_drug_or_biological_or_device_or_medical_supply_4)),
           upper(trim(g.name_of_drug_or_biological_or_device_or_medical_supply_5))],
          'OZEMPIC')
),
rx AS (
    SELECT prscrbr_npi AS npi, tot_clms::BIGINT AS clms,
           prscrbr_npi IN (SELECT npi FROM paid) AS is_paid
    FROM bronze.partd_prescriber_drug
    WHERE _data_year = '2024' AND brnd_name = 'Ozempic'
)
SELECT CASE WHEN is_paid
            THEN ['paid', 'received payment', 'received a payment', 'paid by Novo Nordisk', 'with payment', 'yes']
            ELSE ['unpaid', 'not paid', 'no payment', 'did not receive payment', 'without payment', 'no'] END AS "group",
       count(*) AS prescribers, avg(clms) AS avg_claims
FROM rx
GROUP BY is_paid
ORDER BY is_paid DESC;
