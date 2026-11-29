-- Records whose Specialty_1 is one of the five Internal Medicine cardiology strings; pediatric
-- and nuclear cardiology excluded. Physicians only.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND covered_recipient_specialty_1 IN (
      'Allopathic & Osteopathic Physicians|Internal Medicine|Cardiovascular Disease',
      'Allopathic & Osteopathic Physicians|Internal Medicine|Interventional Cardiology',
      'Allopathic & Osteopathic Physicians|Internal Medicine|Clinical Cardiac Electrophysiology',
      'Allopathic & Osteopathic Physicians|Internal Medicine|Advanced Heart Failure and Transplant Cardiology',
      'Allopathic & Osteopathic Physicians|Internal Medicine|Adult Congenital Heart Disease');
