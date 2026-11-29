-- Generated from eval/templates.yaml (t09) by make templates; don't edit.
-- Exact Specialty_1 strings; physicians only.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025'
  AND covered_recipient_type = 'Covered Recipient Physician'
  AND covered_recipient_specialty_1 IN ('Allopathic & Osteopathic Physicians|Allergy & Immunology', 'Allopathic & Osteopathic Physicians|Allergy & Immunology|Allergy', 'Allopathic & Osteopathic Physicians|Allergy & Immunology|Clinical & Laboratory Immunology', 'Allopathic & Osteopathic Physicians|Internal Medicine|Allergy & Immunology');
