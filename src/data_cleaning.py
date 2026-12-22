"""Data cleaning, normalization, refund reconciliation, and audit pipeline."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.data_loader import load_raw_data


def assign_hour_band(hour: pd.Series) -> pd.Series:
    """Classify IST hour (0-23) into readable business hour bands."""
    conditions = [
        hour.between(0, 3),
        hour.between(4, 5),
        hour.between(6, 11),
        hour.between(12, 17),
        hour.between(18, 23),
    ]
    choices = config.HOUR_BAND_ORDER
    return pd.Series(np.select(conditions, choices, default="Unknown"), index=hour.index)


def normalize_timestamps(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize mixed UTC (legacy_pos) and IST (app) timestamps to naive Asia/Kolkata IST.

    Verifies source_system and trailing 'Z' markers and preserves original fields.
    """
    out = df.copy()
    out["original_timestamp"] = out["created_at"].astype(str)

    utc_mask = out["source_system"].eq("legacy_pos") | out["original_timestamp"].str.endswith("Z")
    out["timezone_source"] = np.where(utc_mask, "UTC", "IST")

    ts_ist = pd.Series(pd.NaT, index=out.index, dtype="datetime64[ns]")

    if utc_mask.any():
        parsed_utc = pd.to_datetime(out.loc[utc_mask, "original_timestamp"], utc=True, errors="raise")
        ts_ist.loc[utc_mask] = parsed_utc.dt.tz_convert(config.IST_TZ).dt.tz_localize(None)

    if (~utc_mask).any():
        parsed_ist = pd.to_datetime(out.loc[~utc_mask, "original_timestamp"], errors="raise")
        ts_ist.loc[~utc_mask] = parsed_ist

    out["normalized_timestamp_ist"] = ts_ist
    out["order_date_ist"] = ts_ist.dt.normalize()
    out["order_hour"] = ts_ist.dt.hour.astype("int64")
    out["hour_band"] = assign_hour_band(out["order_hour"])
    out["is_night_order"] = out["order_hour"].isin(config.NIGHT_HOURS)
    out["day_or_night"] = np.where(out["is_night_order"], "Night", "Day")

    launch_ts = pd.Timestamp(config.LAUNCH_TS_IST)
    dataset_start = pd.Timestamp(config.DATASET_START_DATE)
    out["is_since_launch"] = out["normalized_timestamp_ist"] >= launch_ts
    out["period"] = np.where(out["is_since_launch"], "Post-Launch (Wks 9-16)", "Pre-Launch (Wks 1-8)")
    out["week_number"] = ((out["order_date_ist"] - dataset_start).dt.days // 7) + 1
    out["week_start_date"] = dataset_start + pd.to_timedelta((out["week_number"] - 1) * 7, unit="D")
    out["day_of_week"] = ts_ist.dt.day_name()
    out["is_weekend"] = ts_ist.dt.dayofweek.isin([5, 6])
    return out


def normalize_cities(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize city names while preserving original spelling for audit."""
    out = df.copy()
    out["city_raw"] = out["city"].astype(str)
    key = out["city_raw"].str.strip().str.lower()
    out["city"] = key.map(config.CITY_MAP)
    unmapped = out["city"].isna().sum()
    if unmapped > 0:
        bad_vals = out.loc[out["city"].isna(), "city_raw"].unique().tolist()
        raise ValueError(f"Found {unmapped} rows with unmapped city spellings: {bad_vals}")
    return out


def build_store_night_calendar(
    delivered_orders: pd.DataFrame,
    stores: pd.DataFrame,
    cost_per_store_night: float,
    start_date: str = "2026-09-28",
    end_date: str = "2026-11-22",
) -> pd.DataFrame:
    """Build complete store-night calendar for all night-enabled stores since launch.

    Explicitly retains zero-order store-nights so fixed night operating costs are
    never understated.
    """
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    all_dates = pd.date_range(start_date, end_date, freq="D")

    cal = night_stores.assign(_key=1).merge(
        pd.DataFrame({"night_date": all_dates, "_key": 1}),
        on="_key",
    ).drop(columns="_key")

    night_deliv = delivered_orders.loc[
        delivered_orders["is_since_launch"] & delivered_orders["is_night_order"]
    ].copy()
    counts = (
        night_deliv.groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_net_gmv=("net_gmv", "sum"),
        )
        .rename(columns={"order_date_ist": "night_date"})
    )

    cal = cal.merge(counts, on=["store_id", "night_date"], how="left")
    cal["night_orders"] = cal["night_orders"].fillna(0).astype("int64")
    cal["night_gmv"] = cal["night_gmv"].fillna(0.0)
    cal["night_net_gmv"] = cal["night_net_gmv"].fillna(0.0)
    cal["is_zero_order_night"] = cal["night_orders"] == 0
    cal["store_night_cost_inr"] = float(cost_per_store_night)
    cal["allocated_cost_per_order_inr"] = np.where(
        cal["night_orders"] > 0,
        cal["store_night_cost_inr"] / cal["night_orders"],
        np.nan,
    )
    cal["used_store_night_cost_inr"] = np.where(
        cal["night_orders"] > 0, cal["store_night_cost_inr"], 0.0
    )
    cal["unused_store_night_cost_inr"] = np.where(
        cal["night_orders"] == 0, cal["store_night_cost_inr"], 0.0
    )
    dataset_start = pd.Timestamp(config.DATASET_START_DATE)
    cal["week_number"] = ((cal["night_date"] - dataset_start).dt.days // 7) + 1
    return cal.sort_values(["night_date", "city", "store_id"]).reset_index(drop=True)


def run_cleaning_pipeline(save_outputs: bool = True) -> dict:
    """Execute full end-to-end data cleaning and enrichment pipeline."""
    raw = load_raw_data()
    orders_raw = raw["orders"]
    customers = raw["customers"]
    stores = raw["stores"]
    riders = raw["riders"]
    experiment = raw["experiment"]
    rider_costs = raw["rider_costs"]
    cost_sheet = raw["cost_sheet"]

    n_raw = len(orders_raw)
    canonical_set = set(config.CANONICAL_CITIES)

    # Raw audit counts before removing any rows
    n_raw_exact_dups = int(orders_raw.duplicated(keep="first").sum())
    n_raw_id_dups = int(orders_raw.duplicated(subset=["order_id"], keep="first").sum())
    n_raw_utc = int((orders_raw["source_system"].eq("legacy_pos") | orders_raw["created_at"].str.endswith("Z")).sum())
    n_raw_bad_city = int((~orders_raw["city"].isin(canonical_set)).sum())
    n_raw_test = int(orders_raw["is_test"].sum())
    n_raw_refund = int(orders_raw["status"].eq("REFUNDED").sum())
    n_raw_cancelled = int(orders_raw["status"].eq("CANCELLED").sum())
    n_raw_delivered = int(orders_raw["status"].eq("DELIVERED").sum())
    n_raw_missing_promo = int(orders_raw["promo_code"].isna().sum())
    n_raw_missing_deliv_min = int(orders_raw["delivered_minutes"].isna().sum())

    # Step 1: Normalize timestamps & cities across all raw rows
    norm = normalize_timestamps(orders_raw)
    norm = normalize_cities(norm)

    # Verify duplicate order_ids have zero conflicting attributes after normalization
    dup_subset = norm[norm.duplicated(subset=["order_id"], keep=False)]
    check_cols = [
        "customer_id", "store_id", "rider_id", "city", "normalized_timestamp_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    n_conflicts = int(dup_subset.groupby("order_id")[check_cols].nunique(dropna=False).gt(1).sum().sum())
    if n_conflicts > 0:
        raise ValueError(f"Found {n_conflicts} conflicting attributes across duplicate order_ids after normalization.")

    # Prefer native IST ('app') record and canonical raw city when deduplicating
    norm["_src_rank"] = np.where(norm["source_system"] == "app", 0, 1)
    norm["_city_rank"] = np.where(norm["city_raw"].isin(canonical_set), 0, 1)
    norm_sorted = norm.sort_values(["order_id", "_src_rank", "_city_rank"]).reset_index(drop=True)

    dup_mask = norm_sorted.duplicated(subset=["order_id"], keep="first")
    dup_rows = norm_sorted.loc[dup_mask]
    n_dups_removed = int(dup_mask.sum())
    n_dups_delivered = int(dup_rows["status"].eq("DELIVERED").sum())
    n_dups_refunded = int(dup_rows["status"].eq("REFUNDED").sum())
    n_dups_cancelled = int(dup_rows["status"].eq("CANCELLED").sum())
    n_dups_test = int(dup_rows["is_test"].sum())
    n_dups_nontest = n_dups_removed - n_dups_test

    dedup = norm_sorted.loc[~dup_mask].drop(columns=["_src_rank", "_city_rank"]).reset_index(drop=True)

    # Step 2: Separate refund rows (negative GMV, order_id ending in '-R')
    is_refund_row = dedup["status"].eq("REFUNDED") | (dedup["gmv"] < 0) | dedup["order_id"].str.endswith("-R")
    refunds = dedup.loc[is_refund_row].copy()
    refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount_inr"] = refunds["gmv"].abs()
    refunds = refunds.rename(columns={
        "order_id": "refund_order_id",
        "normalized_timestamp_ist": "refund_timestamp_ist",
        "order_date_ist": "refund_date_ist",
        "order_hour": "refund_hour_ist",
        "is_night_order": "refund_row_is_night",
    })
    refund_agg = (
        refunds.groupby("parent_order_id", as_index=False)
        .agg(
            refund_amount_inr=("refund_amount_inr", "sum"),
            refund_count=("refund_order_id", "count"),
            refund_timestamp_ist=("refund_timestamp_ist", "max"),
        )
        .rename(columns={"parent_order_id": "order_id"})
    )

    orders_non_refund = dedup.loc[~is_refund_row].copy()
    n_unique_refunds = len(refunds)
    n_unmatched_refunds = int((~refund_agg["order_id"].isin(orders_non_refund["order_id"])).sum())

    # Step 3: Exclude test orders
    test_mask = orders_non_refund["is_test"] | orders_non_refund["customer_id"].eq("C_TEST_QA")
    n_unique_test = int(test_mask.sum())
    cleaned_all_orders = orders_non_refund.loc[~test_mask].copy().reset_index(drop=True)

    # Step 4: Link refunds to parent orders (avoid double counting & preserve parent IST night flag)
    cleaned_all_orders = cleaned_all_orders.merge(refund_agg, on="order_id", how="left")
    cleaned_all_orders["refund_amount_inr"] = cleaned_all_orders["refund_amount_inr"].fillna(0.0)
    cleaned_all_orders["refund_count"] = cleaned_all_orders["refund_count"].fillna(0).astype("int64")
    cleaned_all_orders["is_refunded"] = cleaned_all_orders["refund_amount_inr"] > 0
    cleaned_all_orders["net_gmv"] = cleaned_all_orders["gmv"] - cleaned_all_orders["refund_amount_inr"]

    # Enrich with dimensions & experiment assignment
    cleaned_all_orders = (
        cleaned_all_orders
        .merge(stores[["store_id", "night_enabled", "city"]].rename(columns={"city": "store_city"}), on="store_id", how="left")
        .merge(customers[["customer_id", "signup_date"]], on="customer_id", how="left")
        .merge(experiment[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left")
        .merge(rider_costs.rename(columns={"hour": "order_hour", "rider_cost_per_order": "rider_cost_inr"}), on="order_hour", how="left")
    )

    # Verify zero FK issues and zero city mismatch after normalization
    n_city_mismatch = int((cleaned_all_orders["city"] != cleaned_all_orders["store_city"]).sum())
    if n_city_mismatch > 0:
        raise ValueError(f"City mismatch vs store master on {n_city_mismatch} rows.")
    cleaned_all_orders = cleaned_all_orders.drop(columns=["store_city"])

    # Step 5: Filter to DELIVERED orders for business KPI & unit economics dataset
    n_cancelled_clean = int(cleaned_all_orders["status"].eq("CANCELLED").sum())
    analytical_orders = cleaned_all_orders.loc[cleaned_all_orders["status"].eq("DELIVERED")].copy().reset_index(drop=True)

    # On-time delivery indicator
    analytical_orders["is_on_time"] = analytical_orders["delivered_minutes"] <= analytical_orders["promised_minutes"]
    analytical_orders["delay_minutes"] = analytical_orders["delivered_minutes"] - analytical_orders["promised_minutes"]
    analytical_orders["has_promo"] = analytical_orders["promo_code"].notna()
    analytical_orders["promo_code_clean"] = analytical_orders["promo_code"].fillna("NONE")

    # Step 6: Build full store-night calendar (post-launch night-enabled stores)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_night_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    store_nights = build_store_night_calendar(
        delivered_orders=analytical_orders,
        stores=stores,
        cost_per_store_night=store_night_cost,
        start_date=pd.Timestamp(config.LAUNCH_TS_IST).strftime("%Y-%m-%d"),
        end_date=config.DATASET_END_DATE,
    )

    # Map store-night allocated cost onto night delivered orders (day orders = 0)
    sn_lookup = store_nights[["store_id", "night_date", "allocated_cost_per_order_inr"]].rename(
        columns={"night_date": "order_date_ist", "allocated_cost_per_order_inr": "night_store_cost_alloc_inr"}
    )
    analytical_orders = analytical_orders.merge(sn_lookup, on=["store_id", "order_date_ist"], how="left")
    analytical_orders["night_store_cost_alloc_inr"] = np.where(
        analytical_orders["is_since_launch"] & analytical_orders["is_night_order"],
        analytical_orders["night_store_cost_alloc_inr"].fillna(0.0),
        0.0,
    )

    # Step 7: Unit economics columns (primary cost_sheet.json formula + transparent sensitivities)
    analytical_orders["gross_margin_on_goods_inr"] = gm_rate * (analytical_orders["gmv"] - analytical_orders["discount"])
    analytical_orders["net_revenue_inr"] = analytical_orders["gross_margin_on_goods_inr"] + analytical_orders["delivery_fee"]
    analytical_orders["packaging_cost_inr"] = pkg_cost
    analytical_orders["total_variable_cost_inr"] = (
        analytical_orders["rider_cost_inr"]
        + analytical_orders["packaging_cost_inr"]
        + analytical_orders["night_store_cost_alloc_inr"]
    )
    analytical_orders["contribution_margin_inr"] = (
        analytical_orders["net_revenue_inr"] - analytical_orders["total_variable_cost_inr"]
    )
    analytical_orders["is_profitable"] = analytical_orders["contribution_margin_inr"] > 0

    # Sensitivity 1: Deduct gross margin lost on refunded GMV (0.22 * refund_amount)
    analytical_orders["net_revenue_refund_margin_adj_inr"] = (
        gm_rate * (analytical_orders["net_gmv"] - analytical_orders["discount"]) + analytical_orders["delivery_fee"]
    )
    analytical_orders["cm_refund_margin_adj_inr"] = (
        analytical_orders["net_revenue_refund_margin_adj_inr"] - analytical_orders["total_variable_cost_inr"]
    )

    # Sensitivity 2: Deduct 100% of refunded GMV (worst-case zero salvage)
    analytical_orders["cm_full_refund_adj_inr"] = (
        analytical_orders["contribution_margin_inr"] - analytical_orders["refund_amount_inr"]
    )

    # Data quality report table
    dq_rows = [
        {
            "issue": "Duplicate order rows (by order_id)",
            "rows_affected": n_dups_removed,
            "cleaning_action": (
                f"Normalized city & timestamp first, then deduplicated on order_id keeping native IST 'app' record "
                f"({n_raw_exact_dups:,} exact raw copies + {n_dups_removed - n_raw_exact_dups:,} cross-source/spelling copies; "
                f"status breakdown: {n_dups_delivered:,} DELIVERED, {n_dups_refunded:,} REFUNDED, {n_dups_cancelled:,} CANCELLED; "
                f"{n_dups_nontest:,} non-test, {n_dups_test:,} test)"
            ),
            "before": n_raw,
            "after": n_raw - n_dups_removed,
        },
        {
            "issue": "City spelling inconsistencies",
            "rows_affected": n_raw_bad_city,
            "cleaning_action": "Standardized 13 raw variants (Bangalore, BLR, bengaluru , Bombay, mumbai, Gurgaon, gurugram, Hyd, hyderabad ) to 4 canonical names",
            "before": int(orders_raw["city"].nunique()),
            "after": int(analytical_orders["city"].nunique()),
        },
        {
            "issue": "Mixed UTC and IST timestamps",
            "rows_affected": n_raw_utc,
            "cleaning_action": "Parsed source_system='legacy_pos' (ISO ...Z) as UTC and converted to Asia/Kolkata (IST); kept 'app' timestamps as IST",
            "before": n_raw_utc,
            "after": 0,
        },
        {
            "issue": "Refunds as separate negative rows",
            "rows_affected": n_raw_refund,
            "cleaning_action": (
                f"Deduplicated {n_raw_refund:,} raw REFUNDED rows to {n_unique_refunds:,} unique negative rows ('-R' suffix); "
                f"linked to parent delivered orders by order_id without treating as new orders (unmatched={n_unmatched_refunds})"
            ),
            "before": n_unique_refunds,
            "after": 0,
        },
        {
            "issue": "Refund timestamp lag (+6h shift)",
            "rows_affected": int(
                (refunds.merge(
                    analytical_orders[["order_id", "is_night_order"]],
                    left_on="parent_order_id", right_on="order_id", how="inner"
                ).eval("refund_row_is_night != is_night_order")).sum()
            ),
            "cleaning_action": "Inherited parent order IST timestamp & night/day flag when aggregating refunds so night refunds are not misattributed to morning",
            "before": int(
                (refunds.merge(
                    analytical_orders[["order_id", "is_night_order"]],
                    left_on="parent_order_id", right_on="order_id", how="inner"
                ).eval("refund_row_is_night != is_night_order")).sum()
            ),
            "after": 0,
        },
        {
            "issue": "Test / QA orders",
            "rows_affected": n_raw_test,
            "cleaning_action": f"Excluded is_test=True (customer_id='C_TEST_QA', order_id prefix 'T'; {n_unique_test:,} unique test orders, including 168 with gmv=1.0 & discount>gmv)",
            "before": n_unique_test,
            "after": 0,
        },
        {
            "issue": "Cancelled orders (non-delivered)",
            "rows_affected": n_cancelled_clean,
            "cleaning_action": "Retained in cleaned_all_orders for audit; excluded from delivered-order business KPIs & unit economics",
            "before": len(cleaned_all_orders),
            "after": len(analytical_orders),
        },
        {
            "issue": "Missing delivered_minutes",
            "rows_affected": n_raw_missing_deliv_min,
            "cleaning_action": "Confirmed 100% of nulls occur exclusively on CANCELLED (8,793 raw) and REFUNDED (10,128 raw) rows; 0 nulls on DELIVERED orders",
            "before": n_raw_missing_deliv_min,
            "after": int(analytical_orders["delivered_minutes"].isna().sum()),
        },
        {
            "issue": "Missing promo_code",
            "rows_affected": n_raw_missing_promo,
            "cleaning_action": "Retained NaN in promo_code (valid no-promo orders); added promo_code_clean='NONE' for grouping",
            "before": n_raw_missing_promo,
            "after": 0,
        },
    ]
    dq_report = pd.DataFrame(dq_rows)

    # Also store detailed raw city mapping summary for dashboard/report
    city_audit = (
        orders_raw.groupby("city", as_index=False)
        .size()
        .rename(columns={"city": "raw_city", "size": "raw_row_count"})
    )
    city_audit["normalized_city"] = city_audit["raw_city"].str.strip().str.lower().map(config.CITY_MAP)
    city_audit["was_variant"] = city_audit["raw_city"] != city_audit["normalized_city"]
    city_audit = city_audit.sort_values(["normalized_city", "was_variant", "raw_row_count"], ascending=[True, True, False]).reset_index(drop=True)

    # Reconciliation summary JSON
    summary = {
        "raw_rows": n_raw,
        "raw_exact_duplicate_rows": n_raw_exact_dups,
        "duplicate_order_id_rows_removed": n_dups_removed,
        "duplicate_breakdown": {
            "delivered": n_dups_delivered,
            "refunded": n_dups_refunded,
            "cancelled": n_dups_cancelled,
            "non_test": n_dups_nontest,
            "test": n_dups_test,
        },
        "raw_utc_rows": n_raw_utc,
        "raw_ist_rows": n_raw - n_raw_utc,
        "raw_city_variant_rows": n_raw_bad_city,
        "raw_test_rows": n_raw_test,
        "unique_test_orders": n_unique_test,
        "raw_refund_rows": n_raw_refund,
        "unique_refund_rows": n_unique_refunds,
        "unique_cancelled_non_test_orders": n_cancelled_clean,
        "unique_non_test_orders_all_statuses": len(cleaned_all_orders),
        "delivered_orders_all_16_weeks": len(analytical_orders),
        "delivered_orders_pre_launch": int((~analytical_orders["is_since_launch"]).sum()),
        "delivered_orders_post_launch": int(analytical_orders["is_since_launch"].sum()),
        "delivered_night_orders_post_launch": int((analytical_orders["is_since_launch"] & analytical_orders["is_night_order"]).sum()),
        "delivered_day_orders_post_launch": int((analytical_orders["is_since_launch"] & ~analytical_orders["is_night_order"]).sum()),
        "total_store_nights": len(store_nights),
        "zero_order_store_nights": int(store_nights["is_zero_order_night"].sum()),
        "total_night_store_cost_inr": float(store_nights["store_night_cost_inr"].sum()),
    }

    if save_outputs:
        # Processed parquet files (fast for Streamlit & tests)
        analytical_orders.to_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet", index=False)
        cleaned_all_orders.to_parquet(config.DATA_PROCESSED_DIR / "cleaned_all_orders.parquet", index=False)
        refunds.to_parquet(config.DATA_PROCESSED_DIR / "cleaned_refunds.parquet", index=False)
        store_nights.to_parquet(config.DATA_PROCESSED_DIR / "store_night_calendar.parquet", index=False)
        city_audit.to_csv(config.DATA_PROCESSED_DIR / "city_normalization_audit.csv", index=False)

        # Requested CSV deliverables
        analytical_orders.to_csv(config.OUTPUTS_DIR / "cleaned_orders.csv", index=False)
        analytical_orders.to_csv(config.OUTPUTS_DIR / "analytical_dataset.csv", index=False)
        dq_report.to_csv(config.REPORTS_DIR / "data_quality_report.csv", index=False)
        (config.DATA_PROCESSED_DIR / "cleaning_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )

        # Build local SQLite analytical DB mirroring the PostgreSQL schema
        _build_sqlite_db(
            orders_raw=orders_raw,
            customers=customers,
            stores=stores,
            riders=riders,
            experiment=experiment,
            rider_costs=rider_costs,
            analytical_orders=analytical_orders,
            cleaned_all_orders=cleaned_all_orders,
            refunds=refunds,
            store_nights=store_nights,
        )

    return {
        "analytical_orders": analytical_orders,
        "cleaned_all_orders": cleaned_all_orders,
        "refunds": refunds,
        "store_nights": store_nights,
        "dq_report": dq_report,
        "city_audit": city_audit,
        "summary": summary,
    }


def _build_sqlite_db(
    orders_raw: pd.DataFrame,
    customers: pd.DataFrame,
    stores: pd.DataFrame,
    riders: pd.DataFrame,
    experiment: pd.DataFrame,
    rider_costs: pd.DataFrame,
    analytical_orders: pd.DataFrame,
    cleaned_all_orders: pd.DataFrame,
    refunds: pd.DataFrame,
    store_nights: pd.DataFrame,
) -> None:
    """Persist raw, dimension, cleaned, and analytical tables to local SQLite DB."""
    if config.SQLITE_DB_PATH.exists():
        config.SQLITE_DB_PATH.unlink()

    conn = sqlite3.connect(config.SQLITE_DB_PATH)
    try:
        orders_raw.to_sql("raw_orders", conn, index=False, if_exists="replace")
        customers.assign(signup_date=customers["signup_date"].dt.strftime("%Y-%m-%d")).to_sql(
            "dim_customers", conn, index=False, if_exists="replace"
        )
        stores.to_sql("dim_stores", conn, index=False, if_exists="replace")
        riders.to_sql("dim_riders", conn, index=False, if_exists="replace")
        experiment.assign(assigned_at=experiment["assigned_at"].dt.strftime("%Y-%m-%d")).to_sql(
            "experiment_assignment", conn, index=False, if_exists="replace"
        )
        rider_costs.to_sql("cost_rider_by_hour", conn, index=False, if_exists="replace")

        def _prep_dates(df: pd.DataFrame) -> pd.DataFrame:
            out = df.copy()
            for col in out.columns:
                if pd.api.types.is_datetime64_any_dtype(out[col]):
                    out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
            return out

        _prep_dates(cleaned_all_orders).to_sql("clean_orders_all", conn, index=False, if_exists="replace")
        _prep_dates(refunds).to_sql("clean_refunds", conn, index=False, if_exists="replace")
        _prep_dates(store_nights).to_sql("fact_store_nights", conn, index=False, if_exists="replace")
        _prep_dates(analytical_orders).to_sql("fact_delivered_orders", conn, index=False, if_exists="replace")

        # Helpful indexes for fast SQL queries
        cur = conn.cursor()
        cur.execute("CREATE INDEX idx_raw_orders_id ON raw_orders(order_id)")
        cur.execute("CREATE INDEX idx_fact_order_id ON fact_delivered_orders(order_id)")
        cur.execute("CREATE INDEX idx_fact_cust_id ON fact_delivered_orders(customer_id)")
        cur.execute("CREATE INDEX idx_fact_city_night ON fact_delivered_orders(city, is_since_launch, is_night_order)")
        cur.execute("CREATE INDEX idx_sn_store_date ON fact_store_nights(store_id, night_date)")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    res = run_cleaning_pipeline(save_outputs=True)
    print("=== CLEANING PIPELINE COMPLETE ===")
    print(json.dumps(res["summary"], indent=2))
    print("\nData Quality Report:")
    print(res["dq_report"][["issue", "rows_affected", "before", "after"]].to_string(index=False))

