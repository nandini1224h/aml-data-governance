"""Step 1: copy the source data and plant known errors in it.

We keep an answer key of every error planted. Later we compare it with what the
checks found, which tells us how good the checks really are.

Each row gets at most one error. The choice uses a hash of the row number, so
every run plants exactly the same errors.
"""
import duckdb

from config import RAW, SOURCE

# error type -> how many rows out of every 10,000
RATES = {
    "missing_amount": 20,
    "negative_amount": 15,
    "invalid_currency": 20,
    "bad_timestamp": 15,
    "orphan_account": 20,
    "amount_mismatch": 20,
    "decimal_slip": 15,
    "late_arrival": 25,
    "duplicate": 25,
    "format_noise": 100,   # messy but fixable: cleaning should repair it
}

TXN_COLUMNS = """{'ts':'VARCHAR','from_bank':'VARCHAR','from_account':'VARCHAR','to_bank':'VARCHAR',
  'to_account':'VARCHAR','amount_received':'VARCHAR','receiving_currency':'VARCHAR','amount_paid':'VARCHAR',
  'payment_currency':'VARCHAR','payment_format':'VARCHAR','is_laundering':'VARCHAR'}"""


def main():
    for name in ("transactions.csv", "accounts.csv"):
        if not (SOURCE / name).exists():
            raise SystemExit(f"Missing data/source/{name}. Run make_sample.py or add the IBM file.")
    RAW.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    # Turn RATES into "bucket < n" branches of a CASE.
    branches, upper = [], 0
    for error, rate in RATES.items():
        upper += rate
        branches.append(f"WHEN bucket < {upper} THEN '{error}'")
    con.execute(f"""
        CREATE TABLE src AS
        SELECT *, (hash(source_row_id, 'plant') % 10000)::INT AS bucket, (hash(source_row_id, 'vary') % 1000)::INT AS vary
        FROM (SELECT row_number() OVER () AS source_row_id, *
              FROM read_csv(?, header=true, auto_detect=false, delim=',', quote='"', columns={TXN_COLUMNS}))
    """, [str(SOURCE / "transactions.csv")])
    con.execute(f"CREATE TABLE tagged AS SELECT *, CASE {' '.join(branches)} END AS error FROM src")

    # The source has no arrival time, so simulate one: normally 1 to 24 hours after the transaction.
    con.execute("""
        CREATE TABLE raw AS
        SELECT source_row_id,
          CASE WHEN error = 'bad_timestamp' AND vary % 2 = 0 THEN '2022/13/45 99:99'
               WHEN error = 'bad_timestamp' THEN replace(ts, '2022/', '2032/')
               ELSE ts END AS ts,
          from_bank,
          CASE WHEN error = 'orphan_account' THEN 'X' || from_account ELSE from_account END AS from_account,
          to_bank, to_account,
          CASE WHEN error = 'amount_mismatch' THEN printf('%.6f', amount_received::DOUBLE * 1.1 + 1)
               WHEN error = 'decimal_slip' THEN printf('%.6f', amount_received::DOUBLE * 100)
               ELSE amount_received END AS amount_received,
          receiving_currency,
          CASE WHEN error = 'missing_amount' THEN NULL
               WHEN error = 'negative_amount' THEN '-' || amount_paid
               WHEN error = 'decimal_slip' THEN printf('%.6f', amount_paid::DOUBLE * 100)
               ELSE amount_paid END AS amount_paid,
          CASE WHEN error = 'invalid_currency' THEN (['US Dolar', 'XXX', 'Unknown'])[1 + vary % 3]
               WHEN error = 'format_noise' THEN '  ' || upper(payment_currency) || ' '
               ELSE payment_currency END AS payment_currency,
          CASE WHEN error = 'format_noise' THEN lower(payment_format) || ' ' ELSE payment_format END AS payment_format,
          is_laundering,
          strptime(ts, '%Y/%m/%d %H:%M')
            + to_hours((CASE WHEN error = 'late_arrival' THEN 72 + vary % 168 ELSE 1 + vary % 24 END)::INT) AS ingested_at
        FROM tagged
    """)
    # Duplicates: the original stays, and an exact copy is added with a new row number.
    con.execute("""
        CREATE TABLE copies AS
        SELECT (SELECT max(source_row_id) FROM src) + row_number() OVER (ORDER BY source_row_id) AS new_id, source_row_id
        FROM tagged WHERE error = 'duplicate'
    """)
    con.execute("INSERT INTO raw SELECT c.new_id, r.* EXCLUDE (source_row_id) FROM raw r JOIN copies c USING (source_row_id)")

    con.execute("COPY (SELECT * FROM raw ORDER BY source_row_id) TO ? (HEADER)", [str(RAW / "transactions.csv")])
    con.execute("COPY (SELECT * FROM read_csv(?, header=true, all_varchar=true)) TO ? (HEADER)",
                [str(SOURCE / "accounts.csv"), str(RAW / "accounts.csv")])
    con.execute("""
        COPY (SELECT source_row_id, error AS error_type FROM tagged WHERE error IS NOT NULL AND error <> 'duplicate'
              UNION ALL SELECT new_id, 'duplicate' FROM copies ORDER BY 1) TO ? (HEADER)
    """, [str(RAW / "answer_key.csv")])
    n, k = con.execute("SELECT (SELECT count(*) FROM raw), (SELECT count(*) FROM tagged WHERE error IS NOT NULL)").fetchone()
    print(f"Raw data written: {n:,} rows, {k:,} with a planted problem")


if __name__ == "__main__":
    main()
