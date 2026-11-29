-- Royalty or License records whose Specialty_1 is 'Allopathic & Osteopathic Physicians|Orthopaedic
-- Surgery' or one of its subspecialties (keeps out dental orthodontics and chiropractic). Physicians only.
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2024' AND covered_recipient_type = 'Covered Recipient Physician'
  AND nature_of_payment_or_transfer_of_value = 'Royalty or License'
  AND (covered_recipient_specialty_1 = 'Allopathic & Osteopathic Physicians|Orthopaedic Surgery'
       OR covered_recipient_specialty_1 LIKE 'Allopathic & Osteopathic Physicians|Orthopaedic Surgery|%');
