"""The data quality rules. Each one is a query returning the row IDs that FAIL.

action:    quarantine = keep out of reports; flag = keep, but mark for review
threshold: lowest acceptable pass rate (%). Below it, the check opens an issue.
catches:   the planted error this rule is meant to find (None if we plant no such error)
Owners and thresholds are examples. In a bank, the business agrees them.
"""
from config import LATE_HOURS, OUTLIER_MULTIPLE, PERIOD_END, PERIOD_START

CHECKS = [
    dict(id="DQ01", dimension="Completeness", name="Amounts are present", action="quarantine",
         severity="High", threshold=99.9, owner="Payments data owner", catches="missing_amount",
         fix="Ask the source system to resend the rows with amounts",
         sql="SELECT source_row_id FROM stg_transactions WHERE amount_paid IS NULL OR amount_received IS NULL"),
    dict(id="DQ02", dimension="Validity", name="Amounts are above zero", action="quarantine",
         severity="High", threshold=99.9, owner="Payments data owner", catches="negative_amount",
         fix="Confirm whether these are reversals and send them in their own feed",
         sql="SELECT source_row_id FROM stg_transactions WHERE amount_paid <= 0 OR amount_received <= 0"),
    dict(id="DQ03", dimension="Validity", name="Currency is on the approved list", action="quarantine",
         severity="High", threshold=99.9, owner="Reference data owner", catches="invalid_currency",
         fix="Correct the value at source or add the currency to ref_currency",
         sql="SELECT source_row_id FROM stg_transactions WHERE payment_currency IS NULL OR receiving_currency IS NULL"),
    dict(id="DQ04", dimension="Validity", name="Date is real and in the reporting period", action="quarantine",
         severity="High", threshold=99.9, owner="Payments data owner", catches="bad_timestamp",
         fix="Correct the date at source and resend",
         sql=f"""SELECT source_row_id FROM stg_transactions
                 WHERE transaction_ts IS NULL
                    OR transaction_ts::DATE NOT BETWEEN DATE '{PERIOD_START}' AND DATE '{PERIOD_END}'"""),
    dict(id="DQ05", dimension="Uniqueness", name="No repeated transactions", action="quarantine",
         severity="High", threshold=99.9, owner="Data engineering", catches="duplicate",
         fix="Find out why the load ran twice; the first copy is kept",
         sql="""SELECT source_row_id FROM stg_transactions
                QUALIFY row_number() OVER (
                  PARTITION BY transaction_ts, from_account_key, to_account_key, amount_paid, payment_currency,
                               amount_received, receiving_currency, payment_format
                  ORDER BY source_row_id) > 1"""),
    dict(id="DQ06", dimension="Consistency", name="Both accounts exist in the account master", action="quarantine",
         severity="High", threshold=99.9, owner="Customer data owner", catches="orphan_account",
         fix="Match to the account master; an unknown account blocks AML monitoring",
         sql="""SELECT source_row_id FROM stg_transactions t
                WHERE NOT EXISTS (SELECT 1 FROM stg_accounts a WHERE a.account_key = t.from_account_key)
                   OR NOT EXISTS (SELECT 1 FROM stg_accounts a WHERE a.account_key = t.to_account_key)"""),
    dict(id="DQ07", dimension="Consistency", name="Same-currency amounts agree", action="quarantine",
         severity="Medium", threshold=99.9, owner="Payments data owner", catches="amount_mismatch",
         fix="Check for fees or a changed amount between sender and receiver",
         sql="""SELECT source_row_id FROM stg_transactions
                WHERE payment_currency = receiving_currency AND amount_paid > 0 AND amount_paid <> amount_received"""),
    dict(id="DQ08", dimension="Accuracy", name="Amount is in line with the account's history", action="flag",
         severity="Medium", threshold=99.8, owner="Financial crime analytics", catches="decimal_slip",
         fix="Review by hand: could be a decimal error or real suspicious activity",
         sql=f"""WITH typical AS (
                   SELECT from_account_key, payment_currency, median(amount_paid) AS median_paid
                   FROM stg_transactions WHERE amount_paid > 0
                   GROUP BY ALL HAVING count(*) >= 5)
                 SELECT source_row_id FROM stg_transactions JOIN typical USING (from_account_key, payment_currency)
                 WHERE amount_paid > {OUTLIER_MULTIPLE} * median_paid"""),
    dict(id="DQ09", dimension="Timeliness", name=f"Record arrives within {LATE_HOURS} hours", action="flag",
         severity="Low", threshold=99.5, owner="Data engineering", catches="late_arrival",
         fix="Check the delivery schedule of the late feed",
         sql=f"""SELECT source_row_id FROM stg_transactions
                 WHERE ingested_at > transaction_ts + INTERVAL {LATE_HOURS} HOUR"""),
    # Reinvestments and currency conversions normally stay in one account, so they are left out.
    dict(id="DQ10", dimension="Validity", name="Sender and receiver are different accounts", action="flag",
         severity="Low", threshold=99.5, owner="Financial crime analytics", catches=None,
         fix="Ask the source team whether these are real payments or entry errors",
         sql="""SELECT source_row_id FROM stg_transactions
                WHERE from_account_key = to_account_key
                  AND payment_currency = receiving_currency
                  AND payment_format <> 'REINVESTMENT'"""),
    dict(id="DQ11", dimension="Validity", name="Payment method is on the approved list", action="flag",
         severity="Medium", threshold=99.9, owner="Payments data owner", catches=None,
         fix="Correct the payment method at source",
         sql="""SELECT source_row_id FROM stg_transactions
                WHERE payment_format NOT IN ('CHEQUE', 'CREDIT CARD', 'ACH', 'CASH', 'WIRE', 'REINVESTMENT', 'BITCOIN')"""),
]
