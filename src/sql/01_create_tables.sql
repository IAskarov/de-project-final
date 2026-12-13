CREATE TABLE IF NOT EXISTS {staging}.transactions (
    operation_id VARCHAR(64) NOT NULL,
    account_number_from BIGINT,
    account_number_to BIGINT,
    currency_code INTEGER NOT NULL,
    country VARCHAR(64),
    status VARCHAR(32) NOT NULL,
    transaction_type VARCHAR(64) NOT NULL,
    amount BIGINT NOT NULL,
    transaction_dt TIMESTAMP NOT NULL,
    transaction_date DATE NOT NULL
)
ORDER BY transaction_date, operation_id, transaction_dt
SEGMENTED BY HASH(transaction_date, operation_id) ALL NODES
PARTITION BY transaction_date;

CREATE TABLE IF NOT EXISTS {staging}.currencies (
    date_update DATE NOT NULL,
    currency_code INTEGER NOT NULL,
    currency_code_with INTEGER NOT NULL,
    currency_code_div NUMERIC(18, 8) NOT NULL
)
ORDER BY date_update, currency_code, currency_code_with
SEGMENTED BY HASH(date_update, currency_code, currency_code_with) ALL NODES
PARTITION BY date_update;

CREATE TABLE IF NOT EXISTS {staging}.loaded_days (
    business_date DATE NOT NULL,
    transaction_rows INTEGER NOT NULL,
    currency_rows INTEGER NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL
)
ORDER BY business_date
UNSEGMENTED ALL NODES;

CREATE TABLE IF NOT EXISTS {dwh}.global_metrics (
    date_update DATE NOT NULL,
    currency_from INTEGER NOT NULL,
    amount_total NUMERIC(24, 2) NOT NULL,
    cnt_transactions INTEGER NOT NULL,
    avg_transactions_per_account NUMERIC(18, 4) NOT NULL,
    cnt_accounts_make_transactions INTEGER NOT NULL
)
ORDER BY date_update, currency_from
SEGMENTED BY HASH(date_update, currency_from) ALL NODES
PARTITION BY date_update;
