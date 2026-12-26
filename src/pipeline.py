"""Step 2: load -> clean -> check -> model -> verify -> measure -> report."""
import csv

import duckdb

from checks import CHECKS
from config import DB, DOCS, RAW, ROOT
from report import write_dashboard, write_dictionary

MODEL_TABLES = ["dim_entity", "dim_bank", "dim_account", "ref_currency", "fct_transaction", "quarantine_transactions"]


def load(con):
    """Load the files exactly as they are, all as text."""
    con.execute("CREATE OR REPLACE TABLE raw_transactions AS SELECT * REPLACE "
                "(source_row_id::BIGINT AS source_row_id, ingested_at::TIMESTAMP AS ingested_at) "
                "FROM read_csv(?, header=true, all_varchar=true)", [str(RAW / "transactions.csv")])
    con.execute("CREATE OR REPLACE TABLE raw_accounts AS SELECT * FROM read_csv(?, header=true, all_varchar=true)",
                [str(RAW / "accounts.csv")])


def run_sql(con, name):
    con.execute((ROOT / "sql" / name).read_text())


def run_checks(con):
    """Run every rule, keep the failing rows, score each rule and open issues."""
    con.execute("CREATE OR REPLACE TABLE dq_failures (check_id VARCHAR, action VARCHAR, source_row_id BIGINT)")
    con.execute("""CREATE OR REPLACE TABLE dq_results (check_id VARCHAR, dimension VARCHAR, check_name VARCHAR,
        action VARCHAR, rows_tested BIGINT, rows_failed BIGINT, pass_rate DOUBLE, threshold DOUBLE, status VARCHAR)""")
    con.execute("""CREATE OR REPLACE TABLE dq_issue_log (issue_id VARCHAR, check_id VARCHAR, severity VARCHAR,
        rows_affected BIGINT, owner VARCHAR, next_step VARCHAR, status VARCHAR)""")
    total = con.execute("SELECT count(*) FROM stg_transactions").fetchone()[0]
    for c in CHECKS:
        con.execute(f"INSERT INTO dq_failures SELECT ?, ?, source_row_id FROM ({c['sql']})", [c["id"], c["action"]])
        failed = con.execute("SELECT count(*) FROM dq_failures WHERE check_id = ?", [c["id"]]).fetchone()[0]
        rate = 100 * (total - failed) / total
        status = "Pass" if rate >= c["threshold"] else "Below target"
        con.execute("INSERT INTO dq_results VALUES (?,?,?,?,?,?,?,?,?)",
                    [c["id"], c["dimension"], c["name"], c["action"], total, failed, rate, c["threshold"], status])
        if status != "Pass":
            con.execute("INSERT INTO dq_issue_log VALUES (?,?,?,?,?,?,'Open')",
                        [f"ISS-{c['id']}", c["id"], c["severity"], failed, c["owner"], c["fix"]])


def verify_model(con):
    """Tests on the finished tables. Any failure stops the run."""
    tests = {
        "Every raw row is either in the fact table or in quarantine":
            """SELECT (SELECT count(*) FROM raw_transactions)
                    - (SELECT count(*) FROM fct_transaction) - (SELECT count(*) FROM quarantine_transactions)""",
        "Cleaning did not change any amount":
            """SELECT count(*) FROM raw_transactions r JOIN stg_transactions s USING (source_row_id)
               WHERE TRY_CAST(r.amount_paid AS DECIMAL(38,12)) IS DISTINCT FROM s.amount_paid
                  OR TRY_CAST(r.amount_received AS DECIMAL(38,12)) IS DISTINCT FROM s.amount_received""",
        "Transaction IDs are unique":
            "SELECT count(*) - count(DISTINCT transaction_id) FROM fct_transaction",
        "Every sender and receiver is in dim_account":
            """SELECT count(*) FROM fct_transaction f
               LEFT JOIN dim_account a ON a.account_key = f.from_account_key
               LEFT JOIN dim_account b ON b.account_key = f.to_account_key
               WHERE a.account_key IS NULL OR b.account_key IS NULL""",
        "Every account belongs to one known entity":
            """SELECT count(*) FROM dim_account a LEFT JOIN dim_entity e USING (entity_id)
               WHERE e.entity_id IS NULL""",
        "No empty amounts, dates or currencies in the fact table":
            """SELECT count(*) FROM fct_transaction WHERE amount_paid IS NULL OR amount_received IS NULL
               OR transaction_ts IS NULL OR payment_currency IS NULL OR receiving_currency IS NULL""",
    }
    for name, sql in tests.items():
        bad = con.execute(sql).fetchone()[0]
        if bad:
            raise SystemExit(f"MODEL TEST FAILED: {name} ({bad:,} problems)")
        print(f"  ok  {name}")
    return list(tests)


def measure_detection(con):
    """Compare the checks with the answer key of planted errors."""
    con.execute("CREATE OR REPLACE TABLE answer_key AS SELECT source_row_id::BIGINT AS source_row_id, error_type "
                "FROM read_csv(?, header=true, all_varchar=true)", [str(RAW / "answer_key.csv")])
    con.execute("CREATE OR REPLACE TABLE dq_detection (error_type VARCHAR, check_id VARCHAR, planted BIGINT, "
                "caught BIGINT, recall DOUBLE, flagged_but_not_planted BIGINT)")
    for c in CHECKS:
        if c["catches"] is None:
            continue
        con.execute("""
            INSERT INTO dq_detection
            SELECT $e, $c, planted, caught, 100.0 * caught / nullif(planted, 0), extra FROM (SELECT
              (SELECT count(*) FROM answer_key WHERE error_type = $e) AS planted,
              (SELECT count(*) FROM answer_key k JOIN dq_failures f USING (source_row_id)
                WHERE k.error_type = $e AND f.check_id = $c) AS caught,
              (SELECT count(*) FROM dq_failures f LEFT JOIN answer_key k USING (source_row_id)
                WHERE f.check_id = $c AND k.source_row_id IS NULL) AS extra)
        """, {"e": c["catches"], "c": c["id"]})
    # Untidy text should be repaired by cleaning, not rejected.
    return con.execute("""SELECT count(*), count(*) FILTER (s.payment_currency IS NOT NULL
                            AND s.payment_format = upper(trim(s.payment_format)))
                          FROM answer_key k JOIN stg_transactions s USING (source_row_id)
                          WHERE k.error_type = 'format_noise'""").fetchone()


def load_dictionary(con):
    """Read the data dictionary and stop if it does not match the real tables."""
    with open(ROOT / "metadata" / "data_dictionary.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    documented = {(r["table"], r["column"]) for r in rows}
    actual = {(t, c): typ for t, c, typ in con.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns").fetchall() if t in MODEL_TABLES}
    if documented != set(actual):
        raise SystemExit(f"DATA DICTIONARY OUT OF DATE. Undocumented: {sorted(set(actual) - documented)}. "
                         f"No longer exist: {sorted(documented - set(actual))}")
    print(f"  ok  All {len(actual)} columns are documented")
    return [dict(r, type=actual[(r["table"], r["column"])]) for r in rows]


def main():
    if not (RAW / "transactions.csv").exists():
        raise SystemExit("No raw data yet. Run plant_errors.py first.")
    DOCS.mkdir(exist_ok=True)
    con = duckdb.connect(str(DB))
    print("Loading and cleaning"); load(con); run_sql(con, "01_staging.sql")
    print("Running quality checks"); run_checks(con)
    print("Building the model"); run_sql(con, "02_model.sql")
    print("Testing the model"); tests = verify_model(con); dictionary = load_dictionary(con)
    noise = measure_detection(con)
    write_dictionary(dictionary, DOCS / "data_dictionary.md")
    write_dashboard(con, tests, noise, DOCS / "dashboard.html")

    print("\nCheck  Failed   Pass %   Status")
    for r in con.execute("SELECT check_id, rows_failed, pass_rate, status FROM dq_results ORDER BY 1").fetchall():
        print(f"{r[0]}  {r[1]:>7,}  {r[2]:6.2f}   {r[3]}")
    print("\nPlanted error      Planted  Caught  Recall %  Flagged, not planted")
    for r in con.execute("SELECT * EXCLUDE (check_id) FROM dq_detection").fetchall():
        print(f"{r[0]:<18}{r[1]:>8,}{r[2]:>8,}{(r[3] or 0):>10.1f}{r[4]:>12,}")
    p, c = con.execute("SELECT sum(planted), sum(caught) FROM dq_detection").fetchone()
    print(f"{'TOTAL':<18}{p:>8,}{c:>8,}{100 * c / p:>10.1f}")
    print(f"Untidy text repaired: {noise[1]:,} of {noise[0]:,}")
    raw, fact, quar = [con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                       for t in ("raw_transactions", "fct_transaction", "quarantine_transactions")]
    print(f"Rows: {raw:,} raw = {fact:,} report-ready + {quar:,} quarantined")


if __name__ == "__main__":
    main()
