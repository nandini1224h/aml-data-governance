# AML Data Quality and Governance Pipeline

Financial crime reports are only as good as the data behind them. This project takes raw payment data, cleans it, checks it against eleven quality rules, holds back the bad rows, and produces tables that are safe to report from.

I also plant known errors in the data and keep an answer key, so I can measure how many errors the checks catch.

**Tools:** SQL, Python, DuckDB

## How data flows

```mermaid
flowchart LR
  S[Source files] --> P[Plant known errors]
  P --> R[Raw tables]
  P --> K[Answer key]
  R --> T[Staging: clean and standardise]
  T --> C[11 quality checks]
  C -->|quarantine| Q[Quarantine table]
  C -->|pass or flag| F[Fact and dimension tables]
  C --> I[Issue log]
  C --> D[Detection score]
  K --> D
  F --> B[Dashboard]
  Q --> B
  I --> B
  D --> B
```

## Results on the IBM data

IBM's `HI-Small` file has 5,078,345 synthetic transactions. After planting errors, including repeated rows, there were 5,090,962.

| Result | Value |
|---|---|
| Report-ready rows | 5,022,335 (98.65%) |
| Quarantined rows | 68,627 |
| Planted errors caught, all error types | 85,587 of 88,934 (96.2%) |
| Planted errors caught, without decimal errors | 81,185 of 81,340 (99.8%) |
| Undamaged rows quarantined | 8, all exact repeats in the original file |

**What the larger dataset taught me**

- **Cleaning was changing the data.** Amounts were rounded to two decimals, so tiny Bitcoin payments became 0.00 and about 25,800 good rows were quarantined. Amounts now keep six decimals, and a test stops the run if cleaning changes any amount.
- **The unusual-amount check is weak.** It caught 58% of decimal errors but flagged 248,366 rows, and only 1.8% of those were planted errors. Stricter limits missed even more errors. Its rows are marked for review, never removed, and it needs better inputs such as customer type.
- **A simple rule can be wrong.** Flagging every payment where sender and receiver match would have hit about 591,000 rows, mostly reinvestments and currency conversions. Leaving those out cut it to 40,133 rows for review. No such errors were planted, so this check has no detection score.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/make_sample.py     # only if you do not have the IBM data
python src/plant_errors.py
python src/pipeline.py
```

Then open `docs/dashboard.html`.

**Data:** `make_sample.py` creates invented transactions in the same layout as the [IBM AML dataset](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml), which is also synthetic. To use the IBM data, save `HI-Small_Trans.csv` as `data/source/transactions.csv` and `HI-Small_accounts.csv` as `data/source/accounts.csv`.

## What is where

| Path | Purpose |
|---|---|
| `src/plant_errors.py` | Plants errors and saves the answer key |
| `sql/01_staging.sql` | Cleans and converts the raw data |
| `src/checks.py` | The eleven quality rules, with owners and targets |
| `sql/02_model.sql` | Builds the star schema and quarantine table |
| `src/pipeline.py` | Runs everything and tests the result |
| `metadata/data_dictionary.csv` | Meaning, sensitivity and lineage of every column |
| `docs/product_requirements.md` | Users, needs, success measures and roadmap |

## Design choices

- **Quarantine, don't delete.** Bad rows stay visible with the reason they failed, and every raw row is accounted for.
- **Flag unusual amounts, don't block them.** A very large payment could be a typing error or real money laundering. Removing it could hide a crime.
- **The dictionary cannot go stale.** The run stops if a column is added without being documented.

## Known limits

- Amount mismatches between two different currencies are not caught, because there is no exchange rate table.
- The unusual-amount check raises far too many false alarms to be used as it is.
- Arrival times are simulated, and rule targets and owners are examples.
- Detection rates describe the errors planted here. Real errors would be more varied.
