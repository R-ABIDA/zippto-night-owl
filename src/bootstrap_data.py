"""Safe, environment-agnostic data bootstrapper for local dev and Streamlit Cloud deployment.

Resolution order when local `data/processed/*.parquet` files are absent:
  1. Use existing local processed parquet & CSV files (fastest path for local dev).
  2. If `DATABASE_URL` is configured (env var or Streamlit Secrets), pull fact/dimension
     tables directly from PostgreSQL and materialize local parquet + CSV summaries.
  3. If `DATA_URL` is configured (env var or Streamlit Secrets), download the official ZIP,
     extract to `data/raw/extracted/`, and run the full reproducible cleaning & analytics pipeline.
  4. Otherwise raise a clear RuntimeError explaining how to configure a data source.
"""
from __future__ import annotations

import os
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Mapping

import pandas as pd
import requests
from sqlalchemy import create_engine, text

from src import config


REQUIRED_PARQUETS = (
    "analytical_orders.parquet",
    "store_night_calendar.parquet",
    "experiment_user_level.parquet",
)


def has_local_processed_data() -> bool:
    """Return True if all required processed parquet files exist locally."""
    return all((config.DATA_PROCESSED_DIR / name).exists() for name in REQUIRED_PARQUETS)


def _get_setting(key: str, secrets: Mapping | None = None) -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    if secrets is not None:
        try:
            sval = secrets.get(key, "")
            if isinstance(sval, str) and sval.strip():
                return sval.strip()
        except Exception:
            pass
    return ""


def _normalize_pg_url(url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs to use installed psycopg driver cleanly."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def _bootstrap_from_postgres(db_url: str) -> None:
    """Pull core tables from PostgreSQL into `data/processed/` and compute derived outputs."""
    config.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(_normalize_pg_url(db_url), pool_pre_ping=True, future=True)

    with engine.connect() as conn:
        orders = pd.read_sql_query(text("SELECT * FROM fact_delivered_orders"), conn)
        sn = pd.read_sql_query(text("SELECT * FROM fact_store_nights"), conn)
        customers = pd.read_sql_query(text("SELECT * FROM dim_customers"), conn)
        exp = pd.read_sql_query(text("SELECT * FROM experiment_assignment"), conn)
        stores = pd.read_sql_query(text("SELECT * FROM dim_stores"), conn)
        riders = pd.read_sql_query(text("SELECT * FROM dim_riders"), conn)
        rider_costs = pd.read_sql_query(text("SELECT * FROM cost_rider_by_hour"), conn)

    for col in ("normalized_timestamp_ist", "order_date_ist"):
        if col in orders.columns:
            orders[col] = pd.to_datetime(orders[col])
    if "night_date" in sn.columns:
        sn["night_date"] = pd.to_datetime(sn["night_date"])
    if "order_date_ist" in orders.columns:
        ds = pd.Timestamp(config.DATASET_START_DATE)
        orders["week_start_date"] = ds + pd.to_timedelta((orders["week_number"] - 1) * 7, unit="D")
        orders["day_or_night"] = orders["is_night_order"].map({True: "Night", False: "Day"})
        orders["period"] = orders["is_since_launch"].map({True: "Post-Launch (Wks 9-16)", False: "Pre-Launch (Wks 1-8)"})
        orders["is_profitable"] = orders["contribution_margin_inr"] > 0

    orders.to_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet", index=False)
    sn.to_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet", index=False)

    # Save dimension snapshots if raw CSVs aren't present in cloud container
    config.DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    if not config.CUSTOMERS_CSV.exists():
        customers.to_csv(config.CUSTOMERS_CSV, index=False)
    if not config.EXPERIMENT_CSV.exists():
        exp.to_csv(config.EXPERIMENT_CSV, index=False)
    if not config.STORES_CSV.exists():
        stores.to_csv(config.STORES_CSV, index=False)
    if not config.RIDERS_CSV.exists():
        riders.to_csv(config.RIDERS_CSV, index=False)
    if not config.RIDER_COST_CSV.exists():
        rider_costs.to_csv(config.RIDER_COST_CSV, index=False)

    # Recompute experiment & forecast artifacts locally from DB snapshot
    from src.experiment_analysis import run_experiment_analysis
    from src.forecasting import run_night_demand_forecast
    from src.unit_economics import compute_unit_economics_tables

    compute_unit_economics_tables(save_outputs=True)
    run_experiment_analysis(save_outputs=True)
    run_night_demand_forecast(save_outputs=True)


def _bootstrap_from_data_url(data_url: str) -> None:
    """Download official dataset ZIP and execute full cleaning + analytics pipeline."""
    config.DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    resp = requests.get(data_url, timeout=120)
    resp.raise_for_status()
    with zipfile.ZipFile(BytesIO(resp.content)) as zf:
        zf.extractall(config.DATA_RAW_DIR)

    from src.data_cleaning import run_cleaning_pipeline
    from src.data_validation import validate_cleaned_outputs
    from src.experiment_analysis import run_experiment_analysis
    from src.forecasting import run_night_demand_forecast
    from src.unit_economics import answer_12_business_questions, compute_unit_economics_tables

    run_cleaning_pipeline(save_outputs=True)
    validate_cleaned_outputs()
    compute_unit_economics_tables(save_outputs=True)
    answer_12_business_questions(save_outputs=True)
    run_experiment_analysis(save_outputs=True)
    run_night_demand_forecast(save_outputs=True)


def ensure_dashboard_data(secrets: Mapping | None = None) -> str:
    """Ensure required processed parquet files exist; return source used."""
    if has_local_processed_data():
        return "local_processed"

    db_url = _get_setting("DATABASE_URL", secrets)
    if db_url:
        _bootstrap_from_postgres(db_url)
        return "postgresql_bootstrap"

    data_url = _get_setting("DATA_URL", secrets)
    if data_url:
        _bootstrap_from_data_url(data_url)
        return "data_url_bootstrap"

    raise RuntimeError(
        "Processed dataset files are missing and neither DATABASE_URL nor DATA_URL is configured. "
        "For local development run `python -m src.data_cleaning`. "
        "For Streamlit Community Cloud, set DATABASE_URL or DATA_URL in App Settings -> Secrets."
    )

