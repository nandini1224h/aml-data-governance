-- STAGING: one clean, correctly typed row per raw row. Nothing is dropped here.
-- TRY_CAST and try_strptime return NULL for bad values instead of stopping the run.

CREATE OR REPLACE TABLE ref_currency (currency_code VARCHAR PRIMARY KEY, currency_name VARCHAR);
INSERT INTO ref_currency VALUES
  ('USD','US Dollar'), ('EUR','Euro'), ('GBP','UK Pound'), ('INR','Rupee'), ('JPY','Yen'),
  ('CNY','Yuan'), ('CAD','Canadian Dollar'), ('AUD','Australian Dollar'), ('CHF','Swiss Franc'),
  ('MXN','Mexican Peso'), ('BRL','Brazil Real'), ('RUB','Ruble'), ('ILS','Shekel'),
  ('SAR','Saudi Riyal'), ('BTC','Bitcoin');

CREATE OR REPLACE TABLE stg_accounts AS
SELECT
  -- Bank IDs appear as 3, 03 and 003 in different files, so remove leading zeros.
  ltrim(trim("Bank ID"), '0') || '-' || upper(trim("Account Number")) AS account_key,
  ltrim(trim("Bank ID"), '0')   AS bank_id,
  trim("Bank Name")             AS bank_name,
  upper(trim("Account Number")) AS account_number,
  trim("Entity ID")             AS entity_id,
  trim("Entity Name")           AS entity_name
FROM raw_accounts;

CREATE OR REPLACE TABLE stg_transactions AS
SELECT
  r.source_row_id,
  try_strptime(trim(r.ts), '%Y/%m/%d %H:%M')                              AS transaction_ts,
  ltrim(trim(r.from_bank), '0') || '-' || upper(trim(r.from_account))     AS from_account_key,
  ltrim(trim(r.to_bank), '0')   || '-' || upper(trim(r.to_account))       AS to_account_key,
  TRY_CAST(r.amount_paid AS DECIMAL(24,6))                                AS amount_paid,
  p.currency_code                                                         AS payment_currency,
  TRY_CAST(r.amount_received AS DECIMAL(24,6))                            AS amount_received,
  c.currency_code                                                         AS receiving_currency,
  upper(trim(r.payment_format))                                           AS payment_format,
  TRY_CAST(r.is_laundering AS INTEGER) = 1                                AS is_laundering,
  r.ingested_at
FROM raw_transactions r
LEFT JOIN ref_currency p ON lower(p.currency_name) = lower(trim(r.payment_currency))
LEFT JOIN ref_currency c ON lower(c.currency_name) = lower(trim(r.receiving_currency));
