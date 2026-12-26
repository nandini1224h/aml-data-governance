-- MODEL: a star schema. Reports read these tables and nothing else.
-- Rows failing a "quarantine" check are held back. "flag" rows stay, marked for review.

CREATE OR REPLACE TABLE dim_entity AS
SELECT entity_id, min(entity_name) AS entity_name,
       trim(split_part(min(entity_name), '#', 1)) AS entity_type,
       count(DISTINCT account_key) AS account_count
FROM stg_accounts GROUP BY entity_id;

CREATE OR REPLACE TABLE dim_bank AS
SELECT bank_id, min(bank_name) AS bank_name FROM stg_accounts GROUP BY bank_id;

CREATE OR REPLACE TABLE dim_account AS
SELECT account_key, min(account_number) AS account_number, min(bank_id) AS bank_id, min(entity_id) AS entity_id
FROM stg_accounts GROUP BY account_key;

CREATE OR REPLACE TABLE quarantine_transactions AS
SELECT s.*, q.failed_checks
FROM stg_transactions s
JOIN (SELECT source_row_id, string_agg(check_id, ', ' ORDER BY check_id) AS failed_checks
      FROM dq_failures WHERE action = 'quarantine' GROUP BY source_row_id) q USING (source_row_id);

CREATE OR REPLACE TABLE fct_transaction AS
SELECT s.source_row_id AS transaction_id, s.transaction_ts, s.from_account_key, s.to_account_key,
       s.amount_paid, s.payment_currency, s.amount_received, s.receiving_currency,
       s.payment_format, s.is_laundering, s.ingested_at, f.review_flags
FROM stg_transactions s
LEFT JOIN (SELECT source_row_id, string_agg(check_id, ', ' ORDER BY check_id) AS review_flags
           FROM dq_failures WHERE action = 'flag' GROUP BY source_row_id) f USING (source_row_id)
WHERE NOT EXISTS (SELECT 1 FROM quarantine_transactions q WHERE q.source_row_id = s.source_row_id);
