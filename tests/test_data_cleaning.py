"""Automated tests for data cleaning, IST conversion, deduplication, and refund linkage."""
import json
import pandas as pd
from src import config
from src.data_cleaning import normalize_timestamps, normalize_cities


def test_no_duplicate_order_ids():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    all_orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_all_orders.parquet")
    assert orders["order_id"].duplicated().sum() == 0
    assert all_orders["order_id"].duplicated().sum() == 0


def test_no_test_orders_in_clean_data():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    assert orders["is_test"].sum() == 0
    assert (orders["customer_id"] == "C_TEST_QA").sum() == 0
    assert (~orders["order_id"].str.startswith("T")).all()


def test_canonical_cities_only():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    assert set(orders["city"].unique()) == set(config.CANONICAL_CITIES)


def test_night_boundary_classification_ist():
    sample = pd.DataFrame({
        "created_at": [
            "2026-10-01 00:00:00",   # IST midnight -> Night
            "2026-10-01 03:59:59",   # IST 03:59:59 -> Night
            "2026-10-01 04:00:00",   # IST 04:00:00 -> Day
            "2026-10-01T18:30:00Z",  # UTC 18:30 = IST 00:00 next day -> Night
            "2026-10-01T22:29:59Z",  # UTC 22:29:59 = IST 03:59:59 -> Night
            "2026-10-01T22:30:00Z",  # UTC 22:30 = IST 04:00:00 -> Day
        ],
        "source_system": ["app", "app", "app", "legacy_pos", "legacy_pos", "legacy_pos"],
    })
    out = normalize_timestamps(sample)
    assert out["is_night_order"].tolist() == [True, True, False, True, True, False]
    assert out["order_hour"].tolist() == [0, 3, 4, 0, 3, 4]
    assert out["timezone_source"].tolist() == ["IST", "IST", "IST", "UTC", "UTC", "UTC"]


def test_city_normalization_variants():
    sample = pd.DataFrame({"city": ["bengaluru ", "Bangalore", "BLR", "Bombay", "mumbai", "Gurgaon", "Hyd", "hyderabad "]})
    out = normalize_cities(sample)
    assert out["city"].tolist() == [
        "Bengaluru", "Bengaluru", "Bengaluru", "Mumbai", "Mumbai", "Gurugram", "Hyderabad", "Hyderabad"
    ]


def test_refunds_not_counted_as_orders_and_reconcile():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    refunds = pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_refunds.parquet")
    assert (orders["status"] == "REFUNDED").sum() == 0
    assert (orders["gmv"] < 0).sum() == 0
    assert abs(orders["refund_amount_inr"].sum() - refunds["refund_amount_inr"].sum()) < 0.01
    assert abs((orders["gmv"] - orders["refund_amount_inr"] - orders["net_gmv"]).abs().max()) < 1e-6


def test_raw_row_accounting():
    summary = json.loads((config.DATA_PROCESSED_DIR / "cleaning_summary.json").read_text(encoding="utf-8"))
    total = (
        summary["delivered_orders_all_16_weeks"]
        + summary["unique_cancelled_non_test_orders"]
        + summary["unique_test_orders"]
        + summary["unique_refund_rows"]
        + summary["duplicate_order_id_rows_removed"]
    )
    assert total == summary["raw_rows"]

