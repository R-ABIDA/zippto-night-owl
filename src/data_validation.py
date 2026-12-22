"""Automated data validation checks for cleaned Zippto Night Owl datasets."""
from __future__ import annotations

import json
import pandas as pd
import numpy as np
from src import config


def validate_cleaned_outputs() -> dict:
    """Run assertion-based data integrity checks and return summary report."""
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    all_orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_all_orders.parquet")
    refunds = pd.read_parquet(config.DATA_PROCESSED_DIR / "cleaned_refunds.parquet")
    store_nights = pd.read_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet")
    cost_sheet = json.loads(config.COST_SHEET_JSON.read_text(encoding="utf-8"))
    summary = json.loads((config.DATA_PROCESSED_DIR / "cleaning_summary.json").read_text(encoding="utf-8"))

    checks = []

    def _check(name: str, passed: bool, detail: str):
        checks.append({"check": name, "passed": bool(passed), "detail": detail})
        if not passed:
            raise AssertionError(f"VALIDATION FAILED — {name}: {detail}")

    # 1. No duplicate business order IDs
    n_dup = int(orders["order_id"].duplicated().sum())
    _check("unique_order_ids_delivered", n_dup == 0, f"duplicates={n_dup}")
    n_dup_all = int(all_orders["order_id"].duplicated().sum())
    _check("unique_order_ids_all_statuses", n_dup_all == 0, f"duplicates={n_dup_all}")

    # 2. No test orders
    n_test = int(orders["is_test"].sum()) + int(orders["customer_id"].eq("C_TEST_QA").sum())
    _check("no_test_orders", n_test == 0, f"test_rows={n_test}")

    # 3. Only delivered orders in analytical dataset
    statuses = set(orders["status"].unique())
    _check("delivered_only", statuses == {"DELIVERED"}, f"statuses={statuses}")

    # 4. Canonical city names only
    cities = set(orders["city"].unique())
    _check("canonical_cities", cities == set(config.CANONICAL_CITIES), f"cities={sorted(cities)}")

    # 5. Night/day boundary check (00:00-03:59 IST)
    night_hours = set(orders.loc[orders["is_night_order"], "order_hour"].unique())
    day_hours = set(orders.loc[~orders["is_night_order"], "order_hour"].unique())
    _check("night_hour_boundaries", night_hours == {0, 1, 2, 3} and (night_hours & day_hours) == set(),
           f"night={sorted(night_hours)}, day_overlap={sorted(night_hours & day_hours)}")

    # 6. Pre-launch has zero night orders; hours 4 & 5 have zero orders
    pre_night = int(orders.loc[~orders["is_since_launch"] & orders["is_night_order"]].shape[0])
    closed_hrs = int(orders["order_hour"].isin([4, 5]).sum())
    _check("ist_shift_sanity", pre_night == 0 and closed_hrs == 0,
           f"pre_launch_night={pre_night}, closed_hours_4_5={closed_hrs}")

    # 7. Zero non-night-enabled stores fulfilling night orders
    bad_store = int(orders.loc[orders["is_night_order"] & ~orders["night_enabled"]].shape[0])
    _check("night_orders_on_enabled_stores_only", bad_store == 0, f"violations={bad_store}")

    # 8. Refund reconciliation (no double count, sum matches unique refund rows)
    ref_total_from_rows = float(refunds["refund_amount_inr"].sum())
    ref_total_in_orders = float(orders["refund_amount_inr"].sum())
    diff_ref = abs(ref_total_from_rows - ref_total_in_orders)
    _check("refund_reconciliation", diff_ref < 0.01,
           f"refunds_table={ref_total_from_rows:,.2f}, orders_table={ref_total_in_orders:,.2f}, diff={diff_ref:.4f}")

    # 9. Store-night cost reconciliation
    expected_sn_cost = 16 * 56 * float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    actual_sn_table_cost = float(store_nights["store_night_cost_inr"].sum())
    allocated_in_orders = float(orders["night_store_cost_alloc_inr"].sum())
    unused_in_cal = float(store_nights["unused_store_night_cost_inr"].sum())
    _check("store_night_cost_reconciliation",
           abs(actual_sn_table_cost - expected_sn_cost) < 0.01
           and abs((allocated_in_orders + unused_in_cal) - expected_sn_cost) < 0.01,
           f"expected={expected_sn_cost:,.2f}, table={actual_sn_table_cost:,.2f}, allocated={allocated_in_orders:,.2f}, unused={unused_in_cal:,.2f}")

    # 10. Contribution margin arithmetic check
    recalc_nr = float(cost_sheet["gross_margin_on_goods"]) * (orders["gmv"] - orders["discount"]) + orders["delivery_fee"]
    recalc_cm = recalc_nr - orders["rider_cost_inr"] - orders["packaging_cost_inr"] - orders["night_store_cost_alloc_inr"]
    max_cm_err = float(np.abs(orders["contribution_margin_inr"] - recalc_cm).max())
    _check("contribution_margin_arithmetic", max_cm_err < 1e-6, f"max_err={max_cm_err:.2e}")

    # 11. Zero nulls on key analytical fields
    key_cols = ["order_id", "customer_id", "store_id", "rider_id", "city", "normalized_timestamp_ist",
                "gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes",
                "experiment_group", "rider_cost_inr", "contribution_margin_inr"]
    null_counts = {c: int(orders[c].isna().sum()) for c in key_cols if orders[c].isna().sum() > 0}
    _check("no_null_key_fields", len(null_counts) == 0, f"nulls={null_counts}")

    # 12. Raw row count accounting
    acct = (
        summary["delivered_orders_all_16_weeks"]
        + summary["unique_cancelled_non_test_orders"]
        + summary["unique_test_orders"]
        + summary["unique_refund_rows"]
        + summary["duplicate_order_id_rows_removed"]
    )
    _check("raw_row_accounting", acct == summary["raw_rows"], f"sum={acct:,}, raw={summary['raw_rows']:,}")

    result = {"total_checks": len(checks), "passed_checks": len(checks), "checks": checks}
    (config.DATA_PROCESSED_DIR / "validation_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    res = validate_cleaned_outputs()
    print(f"=== VALIDATION PASSED: {res['passed_checks']}/{res['total_checks']} CHECKS ===")
    for c in res["checks"]:
        print(f"  [PASS] {c['check']}: {c['detail']}")

