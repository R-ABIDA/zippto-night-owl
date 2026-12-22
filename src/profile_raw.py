"""Comprehensive profiling script for raw Zippto Night Owl v1.1 dataset."""
import json
from pathlib import Path
import pandas as pd
import numpy as np

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "extracted"

def main():
    print("=" * 80)
    print("DATASET INVENTORY")
    print("=" * 80)
    files = {
        "orders.csv": pd.read_csv(RAW_DIR / "orders.csv", keep_default_na=True, dtype={"city": str, "promo_code": str}),
        "customers.csv": pd.read_csv(RAW_DIR / "customers.csv"),
        "stores.csv": pd.read_csv(RAW_DIR / "stores.csv"),
        "riders.csv": pd.read_csv(RAW_DIR / "riders.csv"),
        "experiment_assignment.csv": pd.read_csv(RAW_DIR / "experiment_assignment.csv"),
        "cost_rider_by_hour.csv": pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv"),
    }
    for name, df in files.items():
        print(f"\n--- {name} | rows={len(df):,} | cols={df.shape[1]} ---")
        for col in df.columns:
            nulls = int(df[col].isna().sum())
            nunique = int(df[col].nunique(dropna=True))
            print(f"  {col:20s} | dtype={str(df[col].dtype):10s} | nulls={nulls:6,} | nunique={nunique:7,}")

    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        print("\n--- cost_sheet.json ---")
        print(json.dumps(json.load(f), indent=2))

    orders = files["orders.csv"]
    customers = files["customers.csv"]
    stores = files["stores.csv"]
    riders = files["riders.csv"]
    exp = files["experiment_assignment.csv"]

    print("\n" + "=" * 80)
    print("DEEP PROFILE: orders.csv")
    print("=" * 80)
    print("\nstatus value counts:")
    print(orders["status"].value_counts(dropna=False).to_string())

    print("\nsource_system value counts:")
    print(orders["source_system"].value_counts(dropna=False).to_string())

    print("\nis_test value counts:")
    print(orders["is_test"].value_counts(dropna=False).to_string())

    print("\ncity value counts (raw, repr):")
    for val, cnt in orders["city"].value_counts(dropna=False).items():
        print(f"  {repr(val):20s}: {cnt:,}")

    print("\npromo_code value counts:")
    print(orders["promo_code"].value_counts(dropna=False).to_string())

    print("\npromised_minutes value counts:")
    print(orders["promised_minutes"].value_counts(dropna=False).to_string())

    print("\ndelivery_fee value counts:")
    print(orders["delivery_fee"].value_counts(dropna=False).to_string())

    print("\nTimestamp format patterns:")
    ts = orders["created_at"].astype(str)
    has_T = ts.str.contains("T", regex=False)
    has_Z = ts.str.endswith("Z")
    has_offset = ts.str.contains(r"[+-]\d\d:\d\d$", regex=True)
    ct = pd.crosstab([orders["source_system"].fillna("NULL"), has_T, has_Z, has_offset], columns="count")
    print(ct.to_string())

    print("\nDuplicates analysis:")
    exact_dups = orders.duplicated(keep="first").sum()
    id_dups = orders.duplicated(subset=["order_id"], keep="first").sum()
    print(f"  Exact duplicate rows (keep=first): {exact_dups:,}")
    print(f"  Duplicate order_id rows (keep=first): {id_dups:,}")
    print(f"  Total rows involved in order_id dups: {orders.duplicated(subset=['order_id'], keep=False).sum():,}")
    if id_dups != exact_dups:
        print("  DIFFERENCE BETWEEN EXACT DUPS AND ORDER_ID DUPS!")
        dup_ids = orders.loc[orders.duplicated(subset=["order_id"], keep=False), "order_id"].unique()
        diffs = []
        for oid in dup_ids[:20]:
            sub = orders[orders["order_id"] == oid]
            if len(sub.drop_duplicates()) > 1:
                diffs.append(oid)
                print(f"  Conflicting dup order_id={oid}:")
                print(sub.to_string())
        print(f"  Sample conflicting count in first 20 dup_ids: {len(diffs)}")
        # Check across all dup_ids
        grp = orders[orders.duplicated(subset=["order_id"], keep=False)].groupby("order_id")
        n_diff_cols = grp.nunique(dropna=False).gt(1).any(axis=1)
        print(f"  Total order_ids with conflicting duplicate rows: {int(n_diff_cols.sum()):,}")
        if n_diff_cols.sum() > 0:
            conflict_cols = grp.nunique(dropna=False).gt(1).sum(axis=0)
            print("  Columns that differ across duplicate order_ids:")
            print(conflict_cols[conflict_cols > 0].to_string())
            sample_ids = n_diff_cols[n_diff_cols].index[:5]
            for oid in sample_ids:
                print(f"\n  Sample conflict {oid}:")
                print(orders[orders["order_id"] == oid].to_string())

    print("\nDuplicate distribution by status, is_test, source_system:")
    dup_mask = orders.duplicated(subset=["order_id"], keep="first")
    print("  by status:", orders.loc[dup_mask, "status"].value_counts(dropna=False).to_dict())
    print("  by is_test:", orders.loc[dup_mask, "is_test"].value_counts(dropna=False).to_dict())
    print("  by source_system:", orders.loc[dup_mask, "source_system"].value_counts(dropna=False).to_dict())

    print("\nTest orders breakdown:")
    test_orders = orders[orders["is_test"] == True]
    print("  by status:", test_orders["status"].value_counts(dropna=False).to_dict())
    print("  by source_system:", test_orders["source_system"].value_counts(dropna=False).to_dict())
    print("  by city:", test_orders["city"].value_counts(dropna=False).to_dict())
    print("  dup order_ids among test:", int(test_orders.duplicated(subset=["order_id"], keep="first").sum()))
    print("  any order_id starting with TEST/test:", int(orders["order_id"].str.upper().str.contains("TEST").sum()))

    print("\nRefund rows analysis:")
    ref = orders[orders["status"] == "REFUNDED"]
    neg_gmv = orders[orders["gmv"] < 0]
    ends_r = orders[orders["order_id"].str.endswith("-R", na=False)]
    print(f"  status==REFUNDED: {len(ref):,}")
    print(f"  gmv < 0: {len(neg_gmv):,}")
    print(f"  order_id endswith '-R': {len(ends_r):,}")
    print("  Unique base order_ids of REFUNDED rows:", ref["order_id"].str.replace(r"-R$", "", regex=True).nunique())
    print("  REFUNDED dup order_ids:", int(ref.duplicated(subset=["order_id"], keep="first").sum()))
    ref_dedup = ref.drop_duplicates(subset=["order_id"], keep="first")
    non_ref_dedup = orders[orders["status"] != "REFUNDED"].drop_duplicates(subset=["order_id"], keep="first")
    ref_base = ref_dedup["order_id"].str.replace(r"-R$", "", regex=True)
    matched = ref_base.isin(non_ref_dedup["order_id"])
    print(f"  Refunds matching a non-refund order_id: {int(matched.sum()):,} / {len(ref_dedup):,}")
    if matched.sum() > 0:
        parent_status = non_ref_dedup.set_index("order_id").loc[ref_base[matched], "status"].value_counts()
        print("  Parent order statuses of refunds:", parent_status.to_dict())
        parent_test = non_ref_dedup.set_index("order_id").loc[ref_base[matched], "is_test"].value_counts()
        print("  Parent is_test of refunds:", parent_test.to_dict())
        # Compare refund gmv to parent gmv
        parent_gmv = non_ref_dedup.set_index("order_id").loc[ref_base[matched], "gmv"].values
        diff_gmv = np.abs(ref_dedup.loc[matched, "gmv"].values) - parent_gmv
        print(f"  |refund_gmv| - parent_gmv summary: min={diff_gmv.min():.4f}, median={np.median(diff_gmv):.4f}, max={diff_gmv.max():.4f}, n_nonzero={int((np.abs(diff_gmv)>0.01).sum())}")
        if (np.abs(diff_gmv) > 0.01).sum() > 0:
            print("  Sample partial/different refunds:")
            sample_idx = np.where(np.abs(diff_gmv) > 0.01)[0][:5]
            for i in sample_idx:
                rrow = ref_dedup.loc[matched].iloc[i]
                prow = non_ref_dedup[non_ref_dedup["order_id"] == rrow["order_id"][:-2]].iloc[0]
                print(f"    refund={rrow['order_id']} gmv={rrow['gmv']} disc={rrow['discount']} fee={rrow['delivery_fee']} | parent={prow['order_id']} gmv={prow['gmv']} disc={prow['discount']} fee={prow['delivery_fee']} status={prow['status']}")

    print("\nRefunds with is_test==True:", int((ref["is_test"] == True).sum()))
    print("Refunds discount!=0:", int((ref["discount"] != 0).sum()), "delivery_fee!=0:", int((ref["delivery_fee"] != 0).sum()))

    print("\nNumeric ranges on non-refund orders:")
    nr = orders[orders["status"] != "REFUNDED"]
    print(nr[["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]].describe().to_string())

    print("\nForeign key checks (orders vs dims):")
    print("  unknown customer_id:", int((~orders["customer_id"].isin(customers["customer_id"])).sum()))
    print("  unknown store_id:", int((~orders["store_id"].isin(stores["store_id"])).sum()))
    print("  unknown rider_id:", int((~orders["rider_id"].isin(riders["rider_id"])).sum()))
    print("  customers missing in experiment:", int((~customers["customer_id"].isin(exp["customer_id"])).sum()))
    print("  experiment missing in customers:", int((~exp["customer_id"].isin(customers["customer_id"])).sum()))
    print("  dup customer_id in customers:", int(customers.duplicated("customer_id").sum()))
    print("  dup customer_id in experiment:", int(exp.duplicated("customer_id").sum()))
    print("  dup store_id in stores:", int(stores.duplicated("store_id").sum()))
    print("  dup rider_id in riders:", int(riders.duplicated("rider_id").sum()))

    print("\nExperiment table summary:")
    print(exp["experiment_group"].value_counts(dropna=False).to_string())
    print(exp["assigned_at"].value_counts(dropna=False).to_string())

    print("\nCustomers city & signup_date:")
    print(customers["city"].value_counts(dropna=False).to_string())
    print(f"  signup_date min={customers['signup_date'].min()} max={customers['signup_date'].max()}")

    print("\nStores night_enabled by city:")
    print(pd.crosstab(stores["city"], stores["night_enabled"]).to_string())

    # Check if night orders appear on non-night-enabled stores or before launch!
    print("\nChecking timestamps after UTC->IST conversion:")
    utc_mask = orders["source_system"] == "legacy_pos"
    ts_utc = pd.to_datetime(orders.loc[utc_mask, "created_at"], utc=True, errors="coerce")
    ts_ist_from_utc = ts_utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ts_app = pd.to_datetime(orders.loc[~utc_mask, "created_at"], errors="coerce")
    print(f"  Unparseable legacy_pos timestamps: {int(ts_utc.isna().sum())}")
    print(f"  Unparseable non-legacy_pos timestamps: {int(ts_app.isna().sum())}")

    orders_ts = orders.copy()
    orders_ts["ts_ist"] = pd.NaT
    orders_ts.loc[utc_mask, "ts_ist"] = ts_ist_from_utc
    orders_ts.loc[~utc_mask, "ts_ist"] = ts_app
    print(f"  ts_ist min={orders_ts['ts_ist'].min()} | max={orders_ts['ts_ist'].max()}")
    orders_ts["hour_ist"] = orders_ts["ts_ist"].dt.hour
    orders_ts["is_night"] = orders_ts["hour_ist"].isin([0, 1, 2, 3])
    orders_ts["since_launch"] = orders_ts["ts_ist"] >= pd.Timestamp("2026-09-28 00:00:00")
    print("\nCheck hour_ist distribution (pre-launch vs post-launch, non-refund, non-test, dedup):")
    clean_chk = orders_ts[(orders_ts["status"] != "REFUNDED") & (orders_ts["is_test"] == False)].drop_duplicates("order_id")
    print(pd.crosstab(clean_chk["hour_ist"], clean_chk["since_launch"]).to_string())

    print("\nCheck store night_enabled vs night orders (since_launch, delivered, non-test, dedup):")
    deliv_post = clean_chk[(clean_chk["status"] == "DELIVERED") & (clean_chk["since_launch"])].merge(stores[["store_id", "city", "night_enabled"]], on="store_id", suffixes=("", "_store"))
    print(pd.crosstab(deliv_post["is_night"], deliv_post["night_enabled"]).to_string())
    # Check raw city mismatch vs store city
    city_map = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai", "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad"}
    deliv_post["city_clean"] = deliv_post["city"].astype(str).str.strip().str.lower().map(city_map)
    mismatches = (deliv_post["city_clean"] != deliv_post["city_store"]).sum()
    print(f"  City mismatch vs store.city: {int(mismatches)}")
    # Check unmapped cities
    unmapped = orders["city"].astype(str).str.strip().str.lower().isin(city_map.keys())
    print(f"  Unmapped city rows: {int((~unmapped).sum())}")
    if (~unmapped).sum() > 0:
        print("  Unmapped values:", orders.loc[~unmapped, "city"].value_counts().to_dict())

    print("\nCheck customer city mismatch vs order store city:")
    cust_chk = deliv_post.merge(customers[["customer_id", "city"]], on="customer_id", suffixes=("", "_cust"))
    print(f"  Order store city != customer city: {int((cust_chk['city_store'] != cust_chk['city_cust']).sum())}")

    print("\nCheck delivered_minutes nulls by status:")
    print(orders.groupby("status")["delivered_minutes"].apply(lambda s: s.isna().sum()).to_dict())

    print("\nCheck customer_id missingness / non-C pattern / order_id patterns:")
    print("  orders with delivered_minutes <= 0:", int((nr["delivered_minutes"] <= 0).sum()))
    print("  orders with gmv == 0:", int((nr["gmv"] == 0).sum()))
    print("  orders with discount > gmv:", int((nr["discount"] > nr["gmv"]).sum()))
    print("  cancelled/other order statuses detail:")
    print(orders.loc[~orders["status"].isin(["DELIVERED", "REFUNDED"]), ["order_id", "status", "gmv", "discount", "delivery_fee", "delivered_minutes", "is_test"]].head(10).to_string())

    print("\nCheck source_system UTC verification by hour distribution (before conversion):")
    raw_app_hour = pd.to_datetime(orders.loc[(orders["source_system"] == "app") & (orders["status"] == "DELIVERED") & (orders["is_test"] == False), "created_at"]).dt.hour
    raw_leg_hour = pd.to_datetime(orders.loc[(orders["source_system"] == "legacy_pos") & (orders["status"] == "DELIVERED") & (orders["is_test"] == False), "created_at"], utc=True).dt.hour
    conv_leg_hour = pd.to_datetime(orders.loc[(orders["source_system"] == "legacy_pos") & (orders["status"] == "DELIVERED") & (orders["is_test"] == False), "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.hour
    comp = pd.DataFrame({
        "app_raw_pct": raw_app_hour.value_counts(normalize=True).sort_index() * 100,
        "legacy_utc_raw_pct": raw_leg_hour.value_counts(normalize=True).sort_index() * 100,
        "legacy_ist_conv_pct": conv_leg_hour.value_counts(normalize=True).sort_index() * 100,
    }).fillna(0).round(2)
    print(comp.to_string())

if __name__ == "__main__":
    main()

