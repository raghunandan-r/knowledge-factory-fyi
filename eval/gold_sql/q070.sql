-- Physician records naming any listed GLP-1 brand in product slots 1-5, case-insensitive exact
-- match; each record counted once however many brands it lists.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND list_has_any(
        [upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_1)),
         upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_2)),
         upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_3)),
         upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_4)),
         upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_5))],
        ['OZEMPIC', 'WEGOVY', 'RYBELSUS', 'VICTOZA', 'SAXENDA', 'TRULICITY', 'BYETTA',
         'BYDUREON', 'MOUNJARO', 'ZEPBOUND']);
