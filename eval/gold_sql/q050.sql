-- Food and Beverage dollars / all general dollars, on physician records whose Specialty_1 is one of
-- the five named Psychiatry & Neurology psychiatry strings (Addiction Medicine is not one).
SELECT 100 * sum(amt) FILTER (WHERE nature_of_payment_or_transfer_of_value = 'Food and Beverage')
       / sum(amt) AS percent
FROM (
    SELECT nature_of_payment_or_transfer_of_value,
           total_amount_of_payment_usdollars::DECIMAL(18, 2) AS amt
    FROM bronze.op_general
    WHERE program_year = '2024' AND covered_recipient_type = 'Covered Recipient Physician'
      AND covered_recipient_specialty_1 IN (
          'Allopathic & Osteopathic Physicians|Psychiatry & Neurology|Psychiatry',
          'Allopathic & Osteopathic Physicians|Psychiatry & Neurology|Child & Adolescent Psychiatry',
          'Allopathic & Osteopathic Physicians|Psychiatry & Neurology|Geriatric Psychiatry',
          'Allopathic & Osteopathic Physicians|Psychiatry & Neurology|Addiction Psychiatry',
          'Allopathic & Osteopathic Physicians|Psychiatry & Neurology|Forensic Psychiatry')
);
