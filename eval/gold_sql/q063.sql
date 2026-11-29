-- Cohort = NPIs with 2023 and 2024 Part D Mounjaro rows, any prescriber type. Paid = any
-- Lilly-family general record with Mounjaro in any slot, to any recipient type, matched on NPI.
-- Change = 2024 minus 2023 Tot_Clms. Labels accept common phrasings of the named groups.
WITH rx AS (
    SELECT a.prscrbr_npi AS npi, b.tot_clms::BIGINT - a.tot_clms::BIGINT AS change
    FROM bronze.partd_prescriber_drug a
    JOIN bronze.partd_prescriber_drug b ON b.prscrbr_npi = a.prscrbr_npi
    WHERE a._data_year = '2023' AND a.brnd_name = 'Mounjaro'
      AND b._data_year = '2024' AND b.brnd_name = 'Mounjaro'
),
paid AS (
    SELECT covered_recipient_npi AS npi, program_year
    FROM bronze.op_general
    WHERE program_year IN ('2023', '2024') AND nullif(trim(covered_recipient_npi), '') IS NOT NULL
      AND applicable_manufacturer_or_applicable_gpo_making_payment_id IN (
            SELECT making_payment_id FROM ref.manufacturer_family
            WHERE family = 'Eli Lilly'
              AND coalesce(from_year, 0) <= program_year::INT
              AND program_year::INT <= coalesce(to_year, 9999))
      AND 'MOUNJARO' IN (upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_1)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_2)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_3)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_4)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_5)))
    GROUP BY ALL
),
grouped AS (
    SELECT change,
           CASE WHEN npi IN (SELECT npi FROM paid WHERE program_year = '2024')
                     AND npi NOT IN (SELECT npi FROM paid WHERE program_year = '2023')
                THEN ['first paid in 2024', 'first paid in PY2024', 'first paid', 'newly paid']
                WHEN npi NOT IN (SELECT npi FROM paid)
                THEN ['never paid', 'paid in neither year', 'neither', 'not paid', 'unpaid'] END AS "group"
    FROM rx
)
SELECT "group", count(*) AS prescribers, median(change) AS median_change_claims
FROM grouped
WHERE "group" IS NOT NULL
GROUP BY "group"
ORDER BY prescribers;
