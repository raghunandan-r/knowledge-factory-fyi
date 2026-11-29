-- Company speaker programs = the non-CME speaker/faculty nature (as in q051). Sum per physician
-- profile ID across every company, then count physicians at $100,000 or more.
SELECT count(*) AS count
FROM (
    SELECT covered_recipient_profile_id
    FROM bronze.op_general
    WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
      AND nature_of_payment_or_transfer_of_value = 'Compensation for services other than consulting, including serving as faculty or as a speaker at a venue other than a continuing education program'
    GROUP BY covered_recipient_profile_id
    HAVING sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) >= 100000
);
