-- Speakers = non-CME speaker nature (as in q051) from Novo Nordisk family IDs (PY2024), Ozempic in
-- any slot, physicians with an NPI. Top 10% = 2023 Part D Ozempic rows at or above the Tot_Clms of
-- row ceil(0.1 x rows) when ranked by claims (ties included). Denominator includes speakers with no row.
WITH speakers AS (
    SELECT DISTINCT covered_recipient_npi AS npi
    FROM bronze.op_general
    WHERE program_year = '2024' AND covered_recipient_type = 'Covered Recipient Physician'
      AND nullif(trim(covered_recipient_npi), '') IS NOT NULL
      AND nature_of_payment_or_transfer_of_value = 'Compensation for services other than consulting, including serving as faculty or as a speaker at a venue other than a continuing education program'
      AND applicable_manufacturer_or_applicable_gpo_making_payment_id IN (
            SELECT making_payment_id FROM ref.manufacturer_family
            WHERE family = 'Novo Nordisk'
              AND coalesce(from_year, 0) <= 2024 AND 2024 <= coalesce(to_year, 9999))
      AND 'OZEMPIC' IN (upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_1)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_2)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_3)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_4)), upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_5)))
),
rx AS (
    SELECT prscrbr_npi AS npi, tot_clms::BIGINT AS claims,
           row_number() OVER (ORDER BY tot_clms::BIGINT DESC) AS rn, count(*) OVER () AS n
    FROM bronze.partd_prescriber_drug
    WHERE _data_year = '2023' AND brnd_name = 'Ozempic'
),
top AS (
    SELECT npi FROM rx
    WHERE claims >= (SELECT claims FROM rx WHERE rn = ceil(0.1 * n))
)
SELECT round(100.0 * count(*) FILTER (WHERE npi IN (SELECT npi FROM top)) / count(*), 4) AS percent
FROM speakers;
