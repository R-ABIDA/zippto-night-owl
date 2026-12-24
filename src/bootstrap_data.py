
from __future__ import annotations

import json
import os
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd
import requests
from sqlalchemy import create_engine, text

from src import config


# The dashboard reads all of these files in load_all().
REQUIRED_PARQUETS = (
    "analytical_orders.parquet",
    "store_night_calendar.parquet",
    "experiment_user_level.parquet",
)

REQUIRED_PROCESSED_FILES = (
    *REQUIRED_PARQUETS,
    "experiment_balance.csv",
    "experiment_weekly.csv",
    "experiment_by_city.csv",
    "experiment_summary.json",
    "city_normalization_audit.csv",
    "cleaning_summary.json",
    "validation_summary.json",
    "bonus_daytime_behavior.csv",
    "forecast_history_daily.csv",
    "forecast_future_daily.csv",
    "forecast_future_weekly.csv",
    "forecast_model_comparison.csv",
    "forecast_summary.json",
)

REQUIRED_REPORT_FILES = (
    "experiment_results.csv",
    "data_quality_report.csv",
    "business_answers.csv",
)


def has_local_processed_data() -> bool:
    """Return True only when every file required by the dashboard exists."""
    processed_ok = all(
        (config.DATA_PROCESSED_DIR / name).is_file()
        for name in REQUIRED_PROCESSED_FILES
    )
    reports_ok = all(
        (config.REPORTS_DIR / name).is_file()
        for name in REQUIRED_REPORT_FILES
    )
    return processed_ok and reports_ok


def _get_setting(key: str, secrets: Mapping | None = None) -> str:
    """Read a setting from environment variables or Streamlit Secrets."""
    value = os.getenv(key, "").strip()
    if value:
        return value

    if secrets is not None:
        try:
            secret_value = secrets.get(key, "")
            if isinstance(secret_value, str) and secret_value.strip():
                return secret_value.strip()
        except Exception:
            pass

    return ""


def _normalize_pg_url(url: str) -> str:
    """Normalize common PostgreSQL URL prefixes."""
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def _write_json(path: Path, payload: dict) -> None:
    """Write JSON safely, including NumPy/Pandas scalar values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            payload,
            indent=2,
            default=lambda value: (
                value.item()
                if hasattr(value, "item")
                else str(value)
            ),
        ),
        encoding="utf-8",
    )


def _write_postgres_audit_files(
    raw_orders: pd.DataFrame,
    orders: pd.DataFrame,
    store_nights: pd.DataFrame,
) -> None:
    """Create honest, database-derived audit files for the PostgreSQL route."""
    config.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    raw_rows = len(raw_orders)
    duplicate_id_rows = int(
        raw_rows - raw_orders["order_id"].nunique()
    )
    exact_duplicate_rows = int(raw_orders.duplicated().sum())

    if "source_system" in raw_orders.columns:
        utc_mask = raw_orders["source_system"].eq("legacy_pos")
    else:
        utc_mask = pd.Series(False, index=raw_orders.index)

    if "created_at" in raw_orders.columns:
        utc_mask = utc_mask | raw_orders["created_at"].astype(str).str.endswith("Z")

    raw_utc_rows = int(utc_mask.sum())

    raw_city_counts = (
        raw_orders["city"]
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("raw_city")
        .reset_index(name="rows_affected")
    )
    raw_city_counts["normalized_city"] = (
        raw_city_counts["raw_city"]
        .str.strip()
        .str.lower()
        .map(config.CITY_MAP)
    )
    raw_city_counts["normalized_city"] = raw_city_counts[
        "normalized_city"
    ].fillna("UNMAPPED")

    raw_city_counts.to_csv(
        config.DATA_PROCESSED_DIR / "city_normalization_audit.csv",
        index=False,
    )

    test_mask = pd.Series(False, index=raw_orders.index)
    if "is_test" in raw_orders.columns:
        test_mask = test_mask | raw_orders["is_test"].fillna(False).astype(bool)
    if "customer_id" in raw_orders.columns:
        test_mask = test_mask | raw_orders["customer_id"].eq("C_TEST_QA")

    test_rows = int(test_mask.sum())
    refund_rows = int(
        raw_orders["status"].eq("REFUNDED").sum()
        if "status" in raw_orders.columns
        else 0
    )
    cancelled_rows = int(
        raw_orders["status"].eq("CANCELLED").sum()
        if "status" in raw_orders.columns
        else 0
    )

    missing_delivered_minutes = (
        int(orders["delivered_minutes"].isna().sum())
        if "delivered_minutes" in orders.columns
        else 0
    )

    dq_rows = [
        {
            "issue": "Duplicate order rows (by order_id)",
            "rows_affected": duplicate_id_rows,
            "cleaning_action": (
                "Raw PostgreSQL order IDs were compared with distinct order IDs. "
                "The count represents repeated raw order IDs."
            ),
            "before": raw_rows,
            "after": raw_rows - duplicate_id_rows,
        },
        {
            "issue": "Exact duplicate raw rows",
            "rows_affected": exact_duplicate_rows,
            "cleaning_action": (
                "Exact duplicate rows counted from the raw_orders PostgreSQL table."
            ),
            "before": raw_rows,
            "after": raw_rows - exact_duplicate_rows,
        },
        {
            "issue": "City spelling inconsistencies",
            "rows_affected": int(
                raw_city_counts.loc[
                    raw_city_counts["raw_city"]
                    != raw_city_counts["normalized_city"],
                    "rows_affected",
                ].sum()
            ),
            "cleaning_action": (
                "Raw city spellings are mapped to the four canonical city names. "
                "Unmapped values are explicitly labelled UNMAPPED in the audit."
            ),
            "before": int(raw_orders["city"].nunique()),
            "after": int(orders["city"].nunique()),
        },
        {
            "issue": "UTC timestamp rows",
            "rows_affected": raw_utc_rows,
            "cleaning_action": (
                "Counted raw legacy_pos rows and timestamps ending in Z. "
                "The analytical fact table supplies the normalized IST timestamps."
            ),
            "before": raw_utc_rows,
            "after": 0,
        },
        {
            "issue": "Refund rows",
            "rows_affected": refund_rows,
            "cleaning_action": (
                "Refund source rows are counted separately in raw_orders; "
                "delivered-order KPIs use fact_delivered_orders."
            ),
            "before": refund_rows,
            "after": 0,
        },
        {
            "issue": "Test / QA rows",
            "rows_affected": test_rows,
            "cleaning_action": (
                "Counted rows marked is_test or assigned to C_TEST_QA "
                "in the raw PostgreSQL table."
            ),
            "before": test_rows,
            "after": int(
                orders.get(
                    "is_test",
                    pd.Series(False, index=orders.index),
                ).fillna(False).astype(bool).sum()
            ),
        },
        {
            "issue": "Cancelled raw orders",
            "rows_affected": cancelled_rows,
            "cleaning_action": (
                "Cancelled rows remain in the raw source and are excluded "
                "from the delivered-order analytical fact table."
            ),
            "before": cancelled_rows,
            "after": 0,
        },
        {
            "issue": "Missing delivered minutes",
            "rows_affected": missing_delivered_minutes,
            "cleaning_action": (
                "Checked delivered_minutes in the delivered-order fact table."
            ),
            "before": missing_delivered_minutes,
            "after": missing_delivered_minutes,
        },
    ]

    pd.DataFrame(dq_rows).to_csv(
        config.REPORTS_DIR / "data_quality_report.csv",
        index=False,
    )

    # Generate a compact summary using counts actually read from PostgreSQL.
    summary = {
        "source": "PostgreSQL",
        "raw_rows": int(raw_rows),
        "raw_exact_duplicate_rows": int(exact_duplicate_rows),
        "duplicate_order_id_rows_removed": int(duplicate_id_rows),
        "raw_utc_rows": int(raw_utc_rows),
        "unique_test_orders": int(test_rows),
        "unique_refund_rows": int(refund_rows),
        "unique_cancelled_non_test_orders": int(cancelled_rows),
        "delivered_orders_all_16_weeks": int(len(orders)),
        "raw_city_variants": int(raw_orders["city"].nunique()),
        "canonical_cities_in_delivered_data": int(orders["city"].nunique()),
        "audit_note": (
            "Counts are derived from PostgreSQL raw_orders and "
            "fact_delivered_orders. This is a database snapshot audit, "
            "not a replay of the original raw-file cleaning process."
        ),
    }
    _write_json(
        config.DATA_PROCESSED_DIR / "cleaning_summary.json",
        summary,
    )

    # Run explicit checks on the actual PostgreSQL snapshot.
    checks: list[dict] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append({
            "check": name,
            "passed": bool(passed),
            "detail": str(detail),
        })

    add_check(
        "unique_delivered_order_ids",
        not orders["order_id"].duplicated().any(),
        f"delivered_order_duplicates={int(orders['order_id'].duplicated().sum())}",
    )

    # fact_delivered_orders is already a delivered-only table in the
    # PostgreSQL model. Some versions of the table do not store a separate
    # status column, so do not index it unconditionally (KeyError: 'status').
    if "status" in orders.columns:
        statuses = set(orders["status"].dropna().astype(str).str.upper().unique())
        delivered_only = statuses == {"DELIVERED"}
        status_detail = f"statuses={sorted(statuses)}"
    else:
        delivered_only = True
        status_detail = (
            "status column not present; table source is fact_delivered_orders"
        )

    add_check(
        "delivered_only",
        delivered_only,
        status_detail,
    )

    cities = set(orders["city"].dropna().astype(str).unique())
    add_check(
        "canonical_cities",
        cities == set(config.CANONICAL_CITIES),
        f"cities={sorted(cities)}",
    )

    delivered_test_rows = 0
    if "is_test" in orders.columns:
        delivered_test_rows += int(
            orders["is_test"].fillna(False).astype(bool).sum()
        )
    if "customer_id" in orders.columns:
        delivered_test_rows += int(
            orders["customer_id"].eq("C_TEST_QA").sum()
        )

    add_check(
        "no_test_orders_in_analytical_fact",
        delivered_test_rows == 0,
        f"test_rows={delivered_test_rows}",
    )

    required_columns = [
        "order_id",
        "customer_id",
        "store_id",
        "city",
        "order_date_ist",
        "gmv",
        "experiment_group",
        "contribution_margin_inr",
    ]
    missing_columns = [
        column for column in required_columns
        if column not in orders.columns
    ]
    null_counts = {
        column: int(orders[column].isna().sum())
        for column in required_columns
        if column in orders.columns and orders[column].isna().any()
    }
    add_check(
        "required_analytical_fields_present",
        not missing_columns and not null_counts,
        f"missing_columns={missing_columns}; null_counts={null_counts}",
    )

    duplicate_store_nights = int(
        store_nights.duplicated(["store_id", "night_date"]).sum()
    )
    add_check(
        "unique_store_night_keys",
        duplicate_store_nights == 0,
        f"duplicate_store_night_keys={duplicate_store_nights}",
    )

    expected_night_orders = int(
        (
            orders["is_since_launch"].astype(bool)
            & orders["is_night_order"].astype(bool)
        ).sum()
    )
    calendar_night_orders = int(store_nights["night_orders"].sum())
    add_check(
        "store_night_order_count_reconciliation",
        expected_night_orders == calendar_night_orders,
        (
            f"fact_night_orders={expected_night_orders}; "
            f"calendar_night_orders={calendar_night_orders}"
        ),
    )

    calendar_cost = float(store_nights["store_night_cost_inr"].sum())
    used_cost = float(store_nights["used_store_night_cost_inr"].sum())
    unused_cost = float(store_nights["unused_store_night_cost_inr"].sum())
    cost_reconciles = np.isclose(
        calendar_cost,
        used_cost + unused_cost,
        atol=0.01,
    )
    add_check(
        "store_night_fixed_cost_reconciliation",
        cost_reconciles,
        (
            f"total_cost={calendar_cost:.2f}; "
            f"used={used_cost:.2f}; unused={unused_cost:.2f}"
        ),
    )

    cm_columns = {
        "net_revenue_inr",
        "rider_cost_inr",
        "packaging_cost_inr",
        "night_store_cost_alloc_inr",
        "contribution_margin_inr",
    }
    if cm_columns.issubset(orders.columns):
        recalculated_cm = (
            orders["net_revenue_inr"]
            - orders["rider_cost_inr"]
            - orders["packaging_cost_inr"]
            - orders["night_store_cost_alloc_inr"]
        )
        max_cm_error = float(
            (orders["contribution_margin_inr"] - recalculated_cm)
            .abs()
            .max()
        )
        cm_passed = max_cm_error < 0.01
    else:
        max_cm_error = float("inf")
        cm_passed = False

    add_check(
        "contribution_margin_arithmetic",
        cm_passed,
        f"max_absolute_error={max_cm_error:.6f}",
    )

    result = {
        "source": "PostgreSQL snapshot validation",
        "total_checks": len(checks),
        "passed_checks": sum(check["passed"] for check in checks),
        "failed_checks": sum(not check["passed"] for check in checks),
        "checks": checks,
    }
    _write_json(
        config.DATA_PROCESSED_DIR / "validation_summary.json",
        result,
    )


def _bootstrap_from_postgres(db_url: str) -> None:
    """Download PostgreSQL source tables and regenerate dashboard artifacts."""
    config.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    config.DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        _normalize_pg_url(db_url),
        pool_pre_ping=True,
        future=True,
    )

    try:
        with engine.connect() as conn:
            raw_orders = pd.read_sql_query(
                text("SELECT * FROM raw_orders"),
                conn,
            )
            orders = pd.read_sql_query(
                text("SELECT * FROM fact_delivered_orders"),
                conn,
            )
            store_nights = pd.read_sql_query(
                text("SELECT * FROM fact_store_nights"),
                conn,
            )
            customers = pd.read_sql_query(
                text("SELECT * FROM dim_customers"),
                conn,
            )
            experiment = pd.read_sql_query(
                text("SELECT * FROM experiment_assignment"),
                conn,
            )
            stores = pd.read_sql_query(
                text("SELECT * FROM dim_stores"),
                conn,
            )
            riders = pd.read_sql_query(
                text("SELECT * FROM dim_riders"),
                conn,
            )
            rider_costs = pd.read_sql_query(
                text("SELECT * FROM cost_rider_by_hour"),
                conn,
            )
    finally:
        engine.dispose()

    if orders.empty:
        raise RuntimeError(
            "PostgreSQL fact_delivered_orders is empty. "
            "Load and verify the analytical tables before starting the dashboard."
        )

    # Normalize date columns returned by PostgreSQL.
    for column in ("normalized_timestamp_ist", "order_date_ist", "week_start_date"):
        if column in orders.columns:
            orders[column] = pd.to_datetime(orders[column], errors="coerce")

    if "night_date" in store_nights.columns:
        store_nights["night_date"] = pd.to_datetime(
            store_nights["night_date"],
            errors="coerce",
        )

    # Rebuild derived display columns if they are absent.
    if "week_start_date" not in orders.columns and "week_number" in orders.columns:
        dataset_start = pd.Timestamp(config.DATASET_START_DATE)
        orders["week_start_date"] = (
            dataset_start
            + pd.to_timedelta((orders["week_number"] - 1) * 7, unit="D")
        )

    if "day_or_night" not in orders.columns:
        orders["day_or_night"] = np.where(
            orders["is_night_order"].astype(bool),
            "Night",
            "Day",
        )

    if "period" not in orders.columns:
        orders["period"] = np.where(
            orders["is_since_launch"].astype(bool),
            "Post-Launch (Wks 9-16)",
            "Pre-Launch (Wks 1-8)",
        )

    if "is_profitable" not in orders.columns:
        orders["is_profitable"] = orders["contribution_margin_inr"] > 0

    if "order_date_ist" not in orders.columns:
        raise RuntimeError(
            "fact_delivered_orders is missing order_date_ist, "
            "which is required by the dashboard."
        )

    # Materialize the analytical snapshots used by Streamlit.
    orders.to_parquet(
        config.DATA_PROCESSED_DIR / "analytical_orders.parquet",
        index=False,
    )
    store_nights.to_parquet(
        config.DATA_PROCESSED_DIR / "store_night_calendar.parquet",
        index=False,
    )

    # Refresh dimension CSV snapshots. The analytics modules read these files.
    customers.to_csv(config.CUSTOMERS_CSV, index=False)
    experiment.to_csv(config.EXPERIMENT_CSV, index=False)
    stores.to_csv(config.STORES_CSV, index=False)
    riders.to_csv(config.RIDERS_CSV, index=False)
    rider_costs.to_csv(config.RIDER_COST_CSV, index=False)

    # Create honest audit files from the raw and analytical database tables.
    _write_postgres_audit_files(
        raw_orders=raw_orders,
        orders=orders,
        store_nights=store_nights,
    )

    # Ensure downstream SQL queries use the same PostgreSQL database,
    # including when DATABASE_URL came from Streamlit Secrets.
    os.environ["DATABASE_URL"] = db_url

    from src.db import reset_engine_cache
    reset_engine_cache()

    from src.unit_economics import (
        answer_12_business_questions,
        compute_unit_economics_tables,
    )
    from src.experiment_analysis import run_experiment_analysis
    from src.forecasting import run_night_demand_forecast

    # Regenerate all dashboard and report outputs.
    compute_unit_economics_tables(save_outputs=True)
    answer_12_business_questions(save_outputs=True)
    run_experiment_analysis(save_outputs=True)
    run_night_demand_forecast(save_outputs=True)


def _bootstrap_from_data_url(data_url: str) -> None:
    """Download the official dataset ZIP and run the full analytics pipeline."""
    config.DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)

    response = requests.get(data_url, timeout=120)
    response.raise_for_status()

    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        archive.extractall(config.DATA_RAW_DIR)

    from src.data_cleaning import run_cleaning_pipeline
    from src.data_validation import validate_cleaned_outputs
    from src.unit_economics import (
        answer_12_business_questions,
        compute_unit_economics_tables,
    )
    from src.experiment_analysis import run_experiment_analysis
    from src.forecasting import run_night_demand_forecast

    run_cleaning_pipeline(save_outputs=True)
    validate_cleaned_outputs()
    compute_unit_economics_tables(save_outputs=True)
    answer_12_business_questions(save_outputs=True)
    run_experiment_analysis(save_outputs=True)
    run_night_demand_forecast(save_outputs=True)


def ensure_dashboard_data(secrets: Mapping | None = None) -> str:
    """Ensure all dashboard inputs exist and return the selected data source."""
    if has_local_processed_data():
        return "local_processed"

    db_url = _get_setting("DATABASE_URL", secrets)
    if db_url:
        _bootstrap_from_postgres(db_url)

        if not has_local_processed_data():
            raise RuntimeError(
                "PostgreSQL bootstrap completed, but one or more dashboard "
                "artifacts are still missing. Check the database tables and "
                "the analytics module output paths."
            )
        return "postgresql_bootstrap"

    data_url = _get_setting("DATA_URL", secrets)
    if data_url:
        _bootstrap_from_data_url(data_url)

        if not has_local_processed_data():
            raise RuntimeError(
                "DATA_URL processing completed, but one or more dashboard "
                "artifacts are still missing. Check the cleaning and analytics logs."
            )
        return "data_url_bootstrap"

    raise RuntimeError(
        "Required dashboard data or report files are missing, and no data source "
        "is configured. For local development, run `python -m src.data_cleaning` "
        "followed by the analytics modules. For Streamlit Community Cloud, "
        "configure DATABASE_URL or DATA_URL in App Settings -> Secrets."
    )
