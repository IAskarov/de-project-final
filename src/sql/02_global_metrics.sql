WITH ranked AS (
    SELECT operation_id, account_number_from, currency_code, amount,
           ROW_NUMBER() OVER (
               PARTITION BY operation_id
               ORDER BY transaction_dt DESC, currency_code, account_number_from,
                        account_number_to, amount
           ) AS version_rank
    FROM {staging}.transactions
    WHERE transaction_date = %s
      AND status = 'done'
      AND account_number_from >= 0
      AND account_number_to >= 0
      AND transaction_type IN (
          'sbp_incoming', 'sbp_outgoing', 'transfer_incoming', 'transfer_outgoing',
          'c2b_partner_incoming', 'c2b_partner_outgoing', 'c2a_incoming'
      )
), usd_rates AS (
    SELECT currency_code, MAX(currency_code_div) AS usd_per_unit
    FROM {staging}.currencies
    WHERE date_update = %s AND currency_code_with = 420
    GROUP BY currency_code
    HAVING MIN(currency_code_div) = MAX(currency_code_div)
       AND MIN(currency_code_div) > 0
)
SELECT CAST(%s AS DATE) AS date_update,
       t.currency_code AS currency_from,
       CASE
           WHEN COUNT(*) = COUNT(CASE WHEN t.currency_code = 420 THEN 1 ELSE r.usd_per_unit END)
           THEN ROUND(SUM(ABS(t.amount) * CASE WHEN t.currency_code = 420
                            THEN 1 ELSE r.usd_per_unit END) / 100, 2)
       END AS amount_total,
       COUNT(*) AS cnt_transactions,
       ROUND(COUNT(*)::NUMERIC(18, 4) / COUNT(DISTINCT t.account_number_from), 4)
           AS avg_transactions_per_account,
       COUNT(DISTINCT t.account_number_from) AS cnt_accounts_make_transactions
FROM ranked t
LEFT JOIN usd_rates r ON r.currency_code = t.currency_code
WHERE t.version_rank = 1
GROUP BY t.currency_code
ORDER BY t.currency_code
