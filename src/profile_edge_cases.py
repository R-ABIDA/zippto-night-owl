"""Inspect subtle edge cases discovered during initial profiling."""
from pathlib import Path
import pandas as pd
import numpy as np

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "extracted"

orders = pd.read_csv(RAW_DIR / "orders.csv", dtype={"city": str, "promo_code": str})
customers = pd.read_csv(RAW_DIR / "customers.csv")
stores = pd.read_csv(RAW_DIR / "stores.csv")
exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv")

utc_mask = orders["source_system"] == "legacy_pos"
ts_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
ts_ist.loc[utc_mask] = pd.to_datetime(orders.loc[utc_mask, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist.loc[~utc_mask] = pd.to_datetime(orders.loc[~utc_mask, "created_at"])
orders["ts_ist"] = ts_ist
orders["date_ist"] = ts_ist.dt.date
orders["hour_ist"] = ts_ist.dt.hour
orders["is_night"] = orders["hour_ist"].isin([0, 1, 2, 3])

# 1. Check unknown customer_ids vs is_test
unk_cust = ~orders["customer_id"].isin(customers["customer_id"])
print("1. unknown customer_id vs is_test crosstab:")
print(pd.crosstab(unk_cust, orders["is_test"]))
print("   Sample test customer_ids:", orders.loc[orders["is_test"], "customer_id"].unique()[:10])

# 2. Check rows on 2026-11-23 (and check week boundaries)
print("\n2. Orders on or after 2026-11-22 00:00 IST by date & hour & source_system:")
late = orders[(orders["ts_ist"] >= "2026-11-22") & (orders["status"] != "REFUNDED") & (~orders["is_test"])].drop_duplicates("order_id")
print(pd.crosstab([late["date_ist"], late["hour_ist"]], late["source_system"]).tail(25).to_string())

# 3. Check 2026-11-23 specifically
on_23 = late[late["ts_ist"] >= "2026-11-23"]
print(f"\n   Total non-test non-refund unique orders on 2026-11-23: {len(on_23)}")
print(on_23[["order_id", "store_id", "created_at", "source_system", "ts_ist", "status", "gmv", "delivery_fee"]].head(15).to_string())

# 4. Check duplicate order_ids: do ANY rows ever differ in normalized timestamp or normalized city?
city_map = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
orders["city_norm"] = orders["city"].str.strip().str.lower().map(city_map)
dup_ids = orders[orders.duplicated("order_id", keep=False)]
check_cols = ["customer_id", "store_id", "rider_id", "city_norm", "ts_ist", "status", "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]
conflicts = dup_ids.groupby("order_id")[check_cols].nunique(dropna=False).gt(1).sum()
print("\n4. Conflicts across duplicate order_ids AFTER normalizing city & timestamp:")
print(conflicts.to_string())
if conflicts.sum() > 0:
    print("   Conflict order_id sample:")
    bad_ids = dup_ids.groupby("order_id")[check_cols].nunique(dropna=False).gt(1).any(axis=1)
    for oid in bad_ids[bad_ids].index[:5]:
        print(dup_ids[dup_ids["order_id"] == oid][["order_id", "city", "city_norm", "created_at", "source_system", "ts_ist", "status", "gmv", "is_test"]])

# 5. Check discount > gmv rows
disc_gt = orders[(orders["status"] != "REFUNDED") & (orders["discount"] > orders["gmv"])].drop_duplicates("order_id")
print(f"\n5. Unique non-refund orders with discount > gmv: {len(disc_gt)}")
print(disc_gt[["order_id", "status", "gmv", "discount", "delivery_fee", "promo_code", "is_test", "ts_ist"]].head(15).to_string())

# 6. Check gmv < 100
low_gmv = orders[(orders["status"] != "REFUNDED") & (~orders["is_test"]) & (orders["gmv"] < 50)].drop_duplicates("order_id")
print(f"\n6. Unique non-test non-refund orders with gmv < 50: {len(low_gmv)}")
print(low_gmv[["order_id", "status", "gmv", "discount", "delivery_fee", "promo_code", "ts_ist"]].head(15).to_string())
print(f"   Orders with gmv == 1.00: {int((low_gmv['gmv'] == 1.0).sum())}")

# 7. Check store-nights with 0 orders (between 2026-09-28 and 2026-11-22 inclusive)
deliv = orders[(orders["status"] == "DELIVERED") & (~orders["is_test"])].drop_duplicates("order_id")
deliv_post = deliv[deliv["ts_ist"] >= "2026-09-28"].copy()
deliv_night = deliv_post[deliv_post["is_night"]].copy()
print(f"\n7. Night delivered orders unique dates: min={deliv_night['date_ist'].min()}, max={deliv_night['date_ist'].max()}, nunique={deliv_night['date_ist'].nunique()}")
night_stores = stores[stores["night_enabled"]]["store_id"].tolist()
dates_56 = pd.date_range("2026-09-28", "2026-11-22", freq="D").date
print(f"   56-day calendar: {len(dates_56)} dates x {len(night_stores)} stores = {len(dates_56)*len(night_stores)} store-nights")
cal_idx = pd.MultiIndex.from_product([night_stores, dates_56], names=["store_id", "date_ist"])
counts = deliv_night.groupby(["store_id", "date_ist"]).size().reindex(cal_idx, fill_value=0)
print(f"   Zero-order store-nights (56-day cal): {int((counts == 0).sum())}")
print(f"   Min/Median/Max orders per store-night: {counts.min()} / {counts.median()} / {counts.max()}")
print("   Zero-order store-nights by store city:")
z = counts.reset_index(name="n_orders").merge(stores[["store_id", "city"]], on="store_id")
print(z.groupby("city").agg(store_nights=("n_orders", "size"), zero_nights=("n_orders", lambda s: (s==0).sum()), total_orders=("n_orders", "sum"), avg_orders=("n_orders", "mean")).to_string())

# Also check if 2026-11-23 has any night orders!
on_23_night = deliv_night[deliv_night["date_ist"] == pd.Timestamp("2026-11-23").date()]
print(f"   Delivered night orders on 2026-11-23: {len(on_23_night)}")

# 8. Check delivery_fee and promo_code by is_night and experiment_group post-launch
dp_exp = deliv_post.merge(exp, on="customer_id")
print("\n8. delivery_fee by (is_night, experiment_group) post-launch:")
print(pd.crosstab([dp_exp["is_night"], dp_exp["experiment_group"]], dp_exp["delivery_fee"]).to_string())
print("\n   promo_code by (is_night, experiment_group) post-launch:")
print(pd.crosstab([dp_exp["is_night"], dp_exp["experiment_group"]], dp_exp["promo_code"].fillna("NONE")).to_string())

# 9. Check refund rows date vs parent order date & is_night
refs = orders[orders["status"] == "REFUNDED"].drop_duplicates("order_id").copy()
refs["parent_id"] = refs["order_id"].str[:-2]
refs_m = refs.merge(deliv[["order_id", "ts_ist", "is_night", "city_norm", "gmv", "discount", "delivery_fee"]], left_on="parent_id", right_on="order_id", suffixes=("_ref", "_ord"))
print(f"\n9. Refunds merged to delivered parents: {len(refs_m)}")
print(f"   Refunds where refund ts == parent ts: {int((refs_m['ts_ist_ref'] == refs_m['ts_ist_ord']).sum())}")
print(f"   Refunds where refund is_night != parent is_night: {int((refs_m['is_night_ref'] != refs_m['is_night_ord']).sum())}")
print(f"   Refunds where refund date != parent date: {int((refs_m['ts_ist_ref'].dt.date != refs_m['ts_ist_ord'].dt.date).sum())}")
print(f"   Refunds on pre-launch orders vs post-launch orders: {(refs_m['ts_ist_ord'] < '2026-09-28').sum()} pre / {(refs_m['ts_ist_ord'] >= '2026-09-28').sum()} post")
print(f"   Refund time lag (hours) min/median/max: {((refs_m['ts_ist_ref'] - refs_m['ts_ist_ord']).dt.total_seconds()/3600).agg(['min','median','max']).to_dict()}")
print(f"   Refunds with |refund_gmv| > parent_gmv: {int((refs_m['gmv_ref'].abs() > refs_m['gmv_ord'] + 0.01).sum())}")
print(f"   Refunds with source_system == legacy_pos: {int((refs_m['source_system'] == 'legacy_pos').sum())}")

# 10. Check raw counts of messy cities, UTC rows, duplicate order_ids BEFORE/AFTER excluding test orders
print("\n10. Exact raw row audit counts:")
print(f"   Raw total rows: {len(orders):,}")
print(f"   Raw UTC rows (source_system=='legacy_pos'): {int((orders['source_system']=='legacy_pos').sum()):,}")
print(f"   Raw UTC rows (ts ends with Z): {int(orders['created_at'].str.endswith('Z').sum()):,}")
canonical = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
print(f"   Raw rows with non-canonical city spelling: {int((~orders['city'].isin(canonical)).sum()):,}")
print(f"   Raw duplicate rows (by order_id, keep=first): {int(orders.duplicated('order_id', keep='first').sum()):,}")
print(f"   Raw duplicate rows (by order_id, excl is_test first): {int(orders[~orders['is_test']].duplicated('order_id', keep='first').sum()):,}")
print(f"   Raw duplicate rows (by order_id, only is_test): {int(orders[orders['is_test']].duplicated('order_id', keep='first').sum()):,}")
print(f"   Raw test rows: {int(orders['is_test'].sum()):,}")
print(f"   Unique test order_ids: {orders.loc[orders['is_test'], 'order_id'].nunique():,}")
print(f"   Total unique order_ids (all): {orders['order_id'].nunique():,}")
print(f"   Total unique non-test, non-refund order_ids: {orders[(~orders['is_test']) & (orders['status']!='REFUNDED')]['order_id'].nunique():,}")
print(f"   Total unique delivered non-test order_ids (all 16 wks): {len(deliv):,}")
print(f"   Total unique delivered non-test order_ids (since launch): {len(deliv_post):,}")
print(f"   Total unique delivered non-test order_ids (pre launch): {len(deliv) - len(deliv_post):,}")

