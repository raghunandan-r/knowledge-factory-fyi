-- Physicians with a PY2025 'Royalty or License' general record and a PY2025 ownership record
-- (self- or family-held) under the same profile ID and the same making-payment ID.
WITH royalty AS (
    SELECT DISTINCT covered_recipient_profile_id AS pid,
           applicable_manufacturer_or_applicable_gpo_making_payment_id AS id
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
      AND nature_of_payment_or_transfer_of_value = 'Royalty or License'
),
owned AS (
    SELECT DISTINCT physician_profile_id AS pid,
           applicable_manufacturer_or_applicable_gpo_making_payment_id AS id
    FROM bronze.op_ownership
    WHERE program_year = '2025'
)
SELECT count(DISTINCT pid) AS count
FROM royalty JOIN owned USING (pid, id);
