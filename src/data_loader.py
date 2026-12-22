"""Data loading utilities for raw and processed Zippto Night Owl datasets."""
import json
import pandas as pd
from src import config


def load_raw_data() -> dict:
    """Load all raw dataset files without modifying source files."""
    orders = pd.read_csv(
        config.ORDERS_CSV,
        dtype={
            "order_id": str,
            "customer_id": str,
            "store_id": str,
            "rider_id": str,
            "city": str,
            "created_at": str,
            "source_system": str,
            "status": str,
            "promo_code": str,
        },
        keep_default_na=True,
    )
    customers = pd.read_csv(config.CUSTOMERS_CSV, parse_dates=["signup_date"])
    stores = pd.read_csv(config.STORES_CSV)
    riders = pd.read_csv(config.RIDERS_CSV)
    experiment = pd.read_csv(config.EXPERIMENT_CSV, parse_dates=["assigned_at"])
    rider_costs = pd.read_csv(config.RIDER_COST_CSV)
    with open(config.COST_SHEET_JSON, "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    return {
        "orders": orders,
        "customers": customers,
        "stores": stores,
        "riders": riders,
        "experiment": experiment,
        "rider_costs": rider_costs,
        "cost_sheet": cost_sheet,
    }


def load_processed_data() -> dict:
    """Load cleaned and analytical processed datasets."""
    return {
        "orders": pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet"),
        "all_orders": pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_all_orders.parquet"),
        "refunds": pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_refunds.parquet"),
        "store_nights": pd.read_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet"),
        "customers": pd.read_csv(config.CUSTOMERS_CSV, parse_dates=["signup_date"]),
        "stores": pd.read_csv(config.STORES_CSV),
        "riders": pd.read_csv(config.RIDERS_CSV),
        "experiment": pd.read_csv(config.EXPERIMENT_CSV, parse_dates=["assigned_at"]),
        "rider_costs": pd.read_csv(config.RIDER_COST_CSV),
        "cost_sheet": json.loads(config.COST_SHEET_JSON.read_text(encoding="utf-8")),
        "data_quality": pd.read_csv(config.REPORTS_DIR / "data_quality_report.csv"),
    }

