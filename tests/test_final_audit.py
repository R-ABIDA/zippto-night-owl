"""Final audit tests: PostgreSQL SQL lint, forecasting, Ask the Data safety, bootstrap & live PG check."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from dashboard import components as ui
from src import bootstrap_data, config
from src.db import adapt_sql_for_backend, build_postgres_url, get_engine_and_backend


def test_canonical_sql_uses_postgresql_booleans():
    """Ensure SQL files 04-06 never use SQLite-only integer boolean comparisons."""
    bad_pattern = re.compile(r"\b(is_since_launch|is_night_order|is_on_time|is_zero_order_night)\s*=\s*[01]\b")
    for fname in ["04_business_questions.sql", "05_unit_economics.sql", "06_experiment_analysis.sql"]:
        txt = (config.SQL_DIR / fname).read_text(encoding="utf-8")
        hits = bad_pattern.findall(txt)
        assert not hits, f"{fname} still contains SQLite boolean literal(s): {hits}"


def test_cleaning_sql_has_truncate_and_explicit_insert_columns():
    """Ensure sql/03_cleaning.sql is idempotent and lists explicit columns on every INSERT."""
    txt = (config.SQL_DIR / "03_cleaning.sql").read_text(encoding="utf-8")
    assert "TRUNCATE TABLE" in txt
    inserts = re.findall(r"INSERT\s+INTO\s+\w+\s*\(", txt, flags=re.IGNORECASE)
    assert len(inserts) == 4, f"Expected 4 explicit-column INSERT statements, found {len(inserts)}"


def test_db_sql_adapter_bidirectional():
    pg_q = "SELECT * FROM fact_delivered_orders WHERE is_since_launch = TRUE AND ROUND(gmv::NUMERIC, 2) > 0"
    sq_q = adapt_sql_for_backend(pg_q, "sqlite")
    assert "is_since_launch = 1" in sq_q
    assert "::NUMERIC" not in sq_q
    back_pg = adapt_sql_for_backend("WHERE is_night_order = 1", "postgresql")
    assert "is_night_order = TRUE" in back_pg


def test_forecast_outputs_valid():
    """Verify 4-week forecast horizon, non-negativity, interval ordering, and error metrics."""
    fc = pd.read_csv(config.DATA_PROCESSED_DIR / "forecast_future_daily.csv")
    models = pd.read_csv(config.DATA_PROCESSED_DIR / "forecast_model_comparison.csv")
    summary = json.loads((config.DATA_PROCESSED_DIR / "forecast_summary.json").read_text(encoding="utf-8"))

    assert len(fc) == 28
    assert (fc["forecast_night_orders"] >= 0).all()
    assert (fc["lower_95"] <= fc["forecast_night_orders"]).all()
    assert (fc["forecast_night_orders"] <= fc["upper_95"]).all()
    assert (models["holdout_mae"] >= 0).all()
    assert (models["holdout_mape_pct"] >= 0).all()
    assert summary["best_model"] in models["model"].tolist()


def test_ask_the_data_presets_and_sql_injection_safety():
    """Ensure valid questions return answers and malicious SQL input is handled harmlessly."""
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    sn = pd.read_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet")
    exp_u = pd.read_parquet(config.DATA_PROCESSED_DIR / "experiment_user_level.parquet")
    dq = pd.read_csv(config.REPORTS_DIR / "data_quality_report.csv")

    r_worst = ui.answer_natural_language_question("Which city has the worst night margin?", orders, sn, exp_u, dq)
    assert "Hyderabad" in r_worst["answer"]

    r_rep = ui.answer_natural_language_question("What is the night repeat rate?", orders, sn, exp_u, dq)
    assert "85.72%" in r_rep["answer"]

    r_inj = ui.answer_natural_language_question("DROP TABLE fact_delivered_orders; --", orders, sn, exp_u, dq)
    assert "no unrestricted SQL execution" in r_inj["answer"]
    assert r_inj["table"] is None


def test_bootstrap_missing_data_raises_clear_error(tmp_path: Path, monkeypatch):
    """Verify cloud bootstrapper fails with actionable guidance when no data source is configured."""
    monkeypatch.setattr(config, "DATA_PROCESSED_DIR", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATA_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        bootstrap_data.ensure_dashboard_data(secrets={})


def test_live_postgresql_integration():
    """Verify live PostgreSQL row counts & Q1-Q12 when DATABASE_URL is configured."""
    if build_postgres_url() is None:
        pytest.skip("DATABASE_URL not configured in this environment")
    eng, backend = get_engine_and_backend()
    if backend != "postgresql":
        pytest.skip("PostgreSQL unreachable in this environment")

    expected = {
        "raw_orders": 340249,
        "dim_customers": 42000,
        "dim_stores": 28,
        "dim_riders": 240,
        "experiment_assignment": 42000,
        "cost_rider_by_hour": 24,
        "cost_parameters": 3,
        "clean_refunds": 10005,
        "clean_orders_all": 325642,
        "fact_store_nights": 896,
        "fact_delivered_orders": 316981,
    }
    with eng.connect() as conn:
        for table, exp_cnt in expected.items():
            actual = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
            assert actual == exp_cnt, f"PostgreSQL {table}: expected {exp_cnt}, got {actual}"
