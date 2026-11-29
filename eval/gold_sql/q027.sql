-- Union of physician profile IDs: general and research recipients, PI 1-5 whose type is
-- 'Covered Recipient Physician', and ownership (Physician_Profile_ID, self- or family-held).
WITH ids AS (
    SELECT covered_recipient_profile_id AS id FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
    UNION
    SELECT covered_recipient_profile_id FROM bronze.op_research
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
    UNION
    SELECT unnest([
        CASE WHEN principal_investigator_1_covered_recipient_type = 'Covered Recipient Physician' THEN principal_investigator_1_profile_id END,
        CASE WHEN principal_investigator_2_covered_recipient_type = 'Covered Recipient Physician' THEN principal_investigator_2_profile_id END,
        CASE WHEN principal_investigator_3_covered_recipient_type = 'Covered Recipient Physician' THEN principal_investigator_3_profile_id END,
        CASE WHEN principal_investigator_4_covered_recipient_type = 'Covered Recipient Physician' THEN principal_investigator_4_profile_id END,
        CASE WHEN principal_investigator_5_covered_recipient_type = 'Covered Recipient Physician' THEN principal_investigator_5_profile_id END])
    FROM bronze.op_research WHERE program_year = '2025'
    UNION
    SELECT physician_profile_id FROM bronze.op_ownership WHERE program_year = '2025'
)
SELECT count(*) AS count FROM ids WHERE nullif(trim(id), '') IS NOT NULL;
