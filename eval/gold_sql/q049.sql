-- Records whose Specialty_1 is Internal Medicine|Medical Oncology or Internal Medicine|Hematology &
-- Oncology (plain Hematology and other oncology boards excluded). Physicians only.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND covered_recipient_specialty_1 IN (
      'Allopathic & Osteopathic Physicians|Internal Medicine|Medical Oncology',
      'Allopathic & Osteopathic Physicians|Internal Medicine|Hematology & Oncology');
