-- Physicians' Travel and Lodging with Country_of_Travel outside the US; 'United States Minor
-- Outlying Islands' and 'Virgin Islands' (city Saint Thomas: the USVI) count as US.
-- part: usd
SELECT sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND nature_of_payment_or_transfer_of_value = 'Travel and Lodging'
  AND country_of_travel NOT IN ('United States', 'United States Minor Outlying Islands', 'Virgin Islands');
-- part: ranked
SELECT country_of_travel AS country, sum(total_amount_of_payment_usdollars::DECIMAL(18, 2)) AS usd
FROM bronze.op_general
WHERE program_year = '2025' AND covered_recipient_type = 'Covered Recipient Physician'
  AND nature_of_payment_or_transfer_of_value = 'Travel and Lodging'
  AND country_of_travel NOT IN ('United States', 'United States Minor Outlying Islands', 'Virgin Islands')
GROUP BY 1
ORDER BY usd DESC
LIMIT 5;
