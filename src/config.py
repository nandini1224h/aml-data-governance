"""Settings shared by every step. Change values here, not inside the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "source"      # original files, never modified
RAW = ROOT / "data" / "raw"            # files with planted errors, what the pipeline reads
DB = ROOT / "data" / "aml.duckdb"      # the local database
DOCS = ROOT / "docs"

# The reporting period this data is supposed to cover.
PERIOD_START = "2022-09-01"
PERIOD_END = "2022-09-30"

# A record arriving more than this many hours after the transaction is late.
LATE_HOURS = 48

# An amount this many times the account's own median is unusual.
OUTLIER_MULTIPLE = 50
