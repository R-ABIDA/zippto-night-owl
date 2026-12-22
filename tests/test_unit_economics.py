"""Automated tests for unit economics and zero-order store-night allocation."""
import json
import numpy as np
import pandas as pd
from src import config
from src.data_cleaning import build_store_night_calendar


def test_cost_sheet_arithmetic():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    cs = json.loads(config.COST_SHEET_JSON.read_text(encoding="utf-8"))
    gm = float(cs["gross_margin_on_goods"])
    pkg = float(cs["packaging_cost_per_order"])

    expected_nr = gm * (orders["gmv"] - orders["discount"]) + orders["delivery_fee"]
    assert np.max(np.abs(orders["net_revenue_inr"] - expected_nr)) < 1e-6

    expected_cm = expected_nr - orders["rider_cost_inr"] - pkg - orders["night_store_cost_alloc_inr"]
    assert np.max(np.abs(orders["contribution_margin_inr"] - expected_cm)) < 1e-6


def test_store_night_cost_reconciliation():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    sn = pd.read_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet")
    cs = json.loads(config.COST_SHEET_JSON.read_text(encoding="utf-8"))

    expected_total = 16 * 56 * float(cs["night_store_cost_per_store_per_night_inr"])
    assert len(sn) == 896
    assert abs(sn["store_night_cost_inr"].sum() - expected_total) < 0.01
    assert abs(orders["night_store_cost_alloc_inr"].sum() + sn["unused_store_night_cost_inr"].sum() - expected_total) < 0.01


def test_zero_order_store_nights_handled_correctly():
    # Synthetic test verifying zero-order nights are retained with full unused cost
    stores = pd.DataFrame({
        "store_id": ["S1", "S2", "S3"],
        "city": ["Bengaluru", "Bengaluru", "Mumbai"],
        "night_enabled": [True, True, False],
    })
    orders = pd.DataFrame({
        "order_id": ["O1", "O2"],
        "store_id": ["S1", "S1"],
        "order_date_ist": [pd.Timestamp("2026-09-28"), pd.Timestamp("2026-09-28")],
        "is_since_launch": [True, True],
        "is_night_order": [True, True],
        "gmv": [500.0, 400.0],
        "net_gmv": [500.0, 400.0],
    })
    cal = build_store_night_calendar(orders, stores, cost_per_store_night=2300.0, start_date="2026-09-28", end_date="2026-09-29")
    assert len(cal) == 4  # 2 night-enabled stores x 2 nights
    assert cal["is_zero_order_night"].sum() == 3
    assert cal["store_night_cost_inr"].sum() == 9200.0
    assert cal["used_store_night_cost_inr"].sum() == 2300.0
    assert cal["unused_store_night_cost_inr"].sum() == 6900.0
    assert cal.loc[(cal["store_id"] == "S1") & (cal["night_date"] == "2026-09-28"), "allocated_cost_per_order_inr"].iloc[0] == 1150.0

