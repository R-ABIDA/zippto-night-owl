"""Central configuration for the Zippto Night Owl analytics project."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Directories
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw" / "extracted"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"
CHARTS_DIR = REPORTS_DIR / "charts"

# Ensure output directories exist
for _d in (DATA_PROCESSED_DIR, OUTPUTS_DIR, REPORTS_DIR, CHARTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Raw input paths
ORDERS_CSV = DATA_RAW_DIR / "orders.csv"
CUSTOMERS_CSV = DATA_RAW_DIR / "customers.csv"
STORES_CSV = DATA_RAW_DIR / "stores.csv"
RIDERS_CSV = DATA_RAW_DIR / "riders.csv"
EXPERIMENT_CSV = DATA_RAW_DIR / "experiment_assignment.csv"
RIDER_COST_CSV = DATA_RAW_DIR / "cost_rider_by_hour.csv"
COST_SHEET_JSON = DATA_RAW_DIR / "cost_sheet.json"

# SQLite local analytical DB fallback (mirrors PostgreSQL schema 1:1)
SQLITE_DB_PATH = DATA_PROCESSED_DIR / "zippto_night_owl.db"

# Business definitions (from questions.md & assignment)
DATASET_START_DATE = "2026-08-03"  # Week 1 Monday (00:00 IST)
LAUNCH_TS_IST = "2026-09-28 00:00:00"  # Week 9 Monday (00:00 IST)
DATASET_END_DATE = "2026-11-22"  # Week 16 Sunday (last order day)
NIGHT_HOURS = (0, 1, 2, 3)  # [00:00, 04:00) IST
IST_TZ = "Asia/Kolkata"

# Canonical city mapping (raw lowercased + stripped -> canonical name)
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}
CANONICAL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]

# Hour band ordering
HOUR_BAND_ORDER = [
    "00:00-03:59 (Night)",
    "04:00-05:59 (Closed)",
    "06:00-11:59 (Morning)",
    "12:00-17:59 (Afternoon)",
    "18:00-23:59 (Evening)",
]

# Dashboard palette
PALETTE = {
    "bg": "#F4F7FB",
    "sidebar": "#142B4A",
    "primary": "#2463A6",
    "secondary": "#4B86C4",
    "night": "#1E293B",
    "day": "#2463A6",
    "accent": "#F59E0B",
    "positive": "#16A34A",
    "negative": "#DC2626",
    "neutral": "#64748B",
    "card_bg": "#FFFFFF",
    "border": "#E2E8F0",
}

