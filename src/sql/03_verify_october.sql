-- Октябрь разбит на 31 инкремент, включая дни без операций.
SELECT COUNT(*) AS daily_loads,
       COUNT(DISTINCT business_date) AS unique_days,
       SUM(transaction_rows) AS raw_transactions,
       SUM(currency_rows) AS rate_rows,
       SUM(CASE WHEN transaction_rows = 0 THEN 1 ELSE 0 END) AS empty_days
FROM VT261117917969__STAGING.loaded_days
WHERE business_date >= DATE '2022-10-01' AND business_date < DATE '2022-11-01';

SELECT COUNT(*) AS metric_rows,
       COUNT(DISTINCT date_update) AS days_with_metrics,
       COUNT(DISTINCT currency_from) AS currencies,
       SUM(cnt_transactions) AS completed_transfers,
       SUM(amount_total) AS total_usd
FROM VT261117917969__DWH.global_metrics
WHERE date_update >= DATE '2022-10-01' AND date_update < DATE '2022-11-01';

-- Ожидается пустой результат.
SELECT date_update, currency_from, COUNT(*) AS duplicates
FROM VT261117917969__DWH.global_metrics
GROUP BY date_update, currency_from
HAVING COUNT(*) > 1;
