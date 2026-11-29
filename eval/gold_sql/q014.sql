-- Records naming two or more distinct products across slots 1-5. Products are reported one
-- slot per drug code, so the same name can fill several slots (LYBALVI on 21,896 records):
-- that's one product, as in q013. Counting filled slots over-counts by 68,007.
SELECT count(*) AS count
FROM bronze.op_general
WHERE program_year = '2025'
  AND len(list_distinct([
        nullif(upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_1)), ''),
        nullif(upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_2)), ''),
        nullif(upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_3)), ''),
        nullif(upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_4)), ''),
        nullif(upper(trim(name_of_drug_or_biological_or_device_or_medical_supply_5)), '')
      ])) >= 2;
