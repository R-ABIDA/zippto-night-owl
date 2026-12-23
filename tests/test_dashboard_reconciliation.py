"""Automated tests reconciling Streamlit dashboard pages & SQL files against analytical outputs."""
from __future__ import annotations

import sqlite3
from pathlib import Path
import pandas as pd
from streamlit.testing.v1 import AppTest

from src import config
from src.db import adapt_sql_for_backend

APP_PATH = str(config.PROJECT_ROOT / "dashboard" / "app.py")


def test_all_dashboard_pages_render_without_exception():
    """Execute every navigation page of dashboard/app.py and assert zero runtime errors."""
    pages = [
        "Executive Overview",
        "Night vs Day Analysis",
        "Unit Economics",
        "City Performance",
        "Customer Analytics",
        "Experiment Analysis",
        "Forecast & Ask the Data",
        "Data Quality & Audit",
    ]
    for page in pages:
        at = AppTest.from_file(APP_PATH, default_timeout=60)
        at.run()
        assert not at.exception, f"Initial load failed: {at.exception}"
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, f"Page '{page}' raised exception: {at.exception}"


def test_dashboard_filter_reconciles_to_analytical_dataset():
    """Verify city sidebar filter actually updates Executive Overview KPI output."""
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    hyb_count = int((orders["city"] == "Hyderabad").sum())

    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    # Select only Hyderabad in City multiselect (first multiselect in sidebar)
    at.sidebar.multiselect[0].set_value(["Hyderabad"]).run()
    assert not at.exception, f"Filtered run raised exception: {at.exception}"
    rendered_html = " ".join(m.value for m in at.markdown)
    assert f"{hyb_count:,}" in rendered_html, f"Expected Hyderabad order count {hyb_count:,} in filtered dashboard KPIs"


def test_sql_files_execute_cleanly():
    """Execute every statement in the analytical SQL scripts against zippto_night_owl.db."""
    conn = sqlite3.connect(config.SQLITE_DB_PATH)
    try:
        for fname in [
            "02_data_quality.sql",
            "04_business_questions.sql",
            "05_unit_economics.sql",
            "06_experiment_analysis.sql",
        ]:
            text = (config.SQL_DIR / fname).read_text(encoding="utf-8")
            stmts = [
                s.strip()
                for s in text.split(";")
                if s.strip()
                and not all(l.strip().startswith("--") or not l.strip() for l in s.splitlines())
            ]
            assert len(stmts) > 0, f"No statements found in {fname}"
            for i, stmt in enumerate(stmts, 1):
                sq_stmt = adapt_sql_for_backend(stmt, "sqlite")
                df = pd.read_sql_query(sq_stmt, conn)
                assert len(df) > 0, f"{fname} statement #{i} returned 0 rows"
    finally:
        conn.close()

