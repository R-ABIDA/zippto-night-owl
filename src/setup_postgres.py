"""Load Zippto Night Owl tables into PostgreSQL using SQLAlchemy + psycopg2 and verify counts.

Usage:
    1. Copy `.env.example` to `.env` and set your PostgreSQL credentials.
    2. Create the database `zippto_night_owl` in pgAdmin or psql:
           CREATE DATABASE zippto_night_owl;
    3. Run:
           python -m src.setup_postgres
"""
from __future__ import annotations

import json
import sys

import pandas as pd
from sqlalchemy import create_engine, text

from src import config
from src.data_loader import load_raw_data
from src.db import build_postgres_url, reset_engine_cache, run_query
from src.unit_economics import answer_12_business_questions


def _prep_df_for_sql(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    return out


def load_into_postgres() -> None:
    pg_url = build_postgres_url()
    if pg_url is None:
        print("ERROR: No PostgreSQL credentials found.")
        print("Copy `.env.example` to `.env` and fill in DATABASE_URL (or PGUSER/PGPASSWORD/PGDATABASE).")
        sys.exit(1)

    print("Connecting to PostgreSQL...")
    engine = create_engine(pg_url, pool_pre_ping=True, future=True)
    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version()")).scalar()
        print(f"Connected: {ver}")

    raw = load_raw_data()
    p = config.DATA_PROCESSED_DIR
    tables = {
        "raw_orders": raw["orders"],
        "dim_customers": raw["customers"].assign(signup_date=raw["customers"]["signup_date"].dt.strftime("%Y-%m-%d")),
        "dim_stores": raw["stores"],
        "dim_riders": raw["riders"],
        "experiment_assignment": raw["experiment"].assign(assigned_at=raw["experiment"]["assigned_at"].dt.strftime("%Y-%m-%d")),
        "cost_rider_by_hour": raw["rider_costs"],
        "clean_orders_all": _prep_df_for_sql(pd.read_parquet(p / "cleaned_all_orders.parquet")),
        "clean_refunds": _prep_df_for_sql(pd.read_parquet(p / "cleaned_refunds.parquet")),
        "fact_store_nights": _prep_df_for_sql(pd.read_parquet(p / "store_night_calendar.parquet")),
        "fact_delivered_orders": _prep_df_for_sql(pd.read_parquet(p / "analytical_orders.parquet")),
    }

    for name, df in tables.items():
        print(f"Loading {name} ({len(df):,} rows)...", end=" ", flush=True)
        df.to_sql(name, engine, if_exists="replace", index=False, method="multi", chunksize=5000)
        print("done.")

    # Add useful PostgreSQL indexes
    index_sql = [
        "CREATE INDEX IF NOT EXISTS idx_raw_orders_id ON raw_orders(order_id);",
        "CREATE INDEX IF NOT EXISTS idx_fact_order_id ON fact_delivered_orders(order_id);",
        "CREATE INDEX IF NOT EXISTS idx_fact_cust_id ON fact_delivered_orders(customer_id);",
        "CREATE INDEX IF NOT EXISTS idx_fact_city_night ON fact_delivered_orders(city, is_since_launch, is_night_order);",
        "CREATE INDEX IF NOT EXISTS idx_sn_store_date ON fact_store_nights(store_id, night_date);",
    ]
    with engine.begin() as conn:
        for stmt in index_sql:
            conn.execute(text(stmt))

    # Reconcile row counts
    print("\nPostgreSQL Row Count Reconciliation:")
    with engine.connect() as conn:
        for name, df in tables.items():
            cnt = conn.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar()
            status = "OK" if cnt == len(df) else "MISMATCH"
            print(f"  {name:24s} | expected={len(df):7,} | postgres={cnt:7,} | {status}")
            if cnt != len(df):
                raise RuntimeError(f"Row count mismatch on {name}: expected {len(df)}, got {cnt}")

    # Verify Q1-Q12 run natively on PostgreSQL
    reset_engine_cache()
    ans = answer_12_business_questions(save_outputs=False)
    print(f"\nVerified all {len(ans)} business questions execute cleanly on PostgreSQL!")
    print(json.dumps({"backend": "postgresql", "tables_loaded": len(tables), "questions_verified": len(ans)}, indent=2))


if __name__ == "__main__":
    load_into_postgres()

