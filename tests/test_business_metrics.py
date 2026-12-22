"""Automated tests verifying business answers match analytical datasets & SQL."""
import sqlite3
import pandas as pd
from src import config


def test_business_answers_table_complete():
    ans = pd.read_csv(config.REPORTS_DIR / "business_answers.csv")
    assert len(ans) == 12
    assert ans["question_id"].tolist() == [f"Q{i}" for i in range(1, 13)]
    assert (ans["validation_status"] == "Validated").all()
    assert ans["sql_query"].notna().all()


def test_sqlite_matches_parquet_counts():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    conn = sqlite3.connect(config.SQLITE_DB_PATH)
    try:
        cnt = pd.read_sql_query("SELECT COUNT(*) AS n FROM fact_delivered_orders;", conn).iloc[0]["n"]
        post_net_gmv = pd.read_sql_query("SELECT SUM(net_gmv) AS s FROM fact_delivered_orders WHERE is_since_launch = 1;", conn).iloc[0]["s"]
        night_cm = pd.read_sql_query(
            "SELECT SUM(contribution_margin_inr) AS s FROM fact_delivered_orders WHERE is_since_launch = 1 AND is_night_order = 1;", conn
        ).iloc[0]["s"]
    finally:
        conn.close()

    assert int(cnt) == len(orders)
    post = orders.loc[orders["is_since_launch"]]
    assert abs(float(post_net_gmv) - float(post["net_gmv"].sum())) < 0.01
    assert abs(float(night_cm) - float(post.loc[post["is_night_order"], "contribution_margin_inr"].sum())) < 0.01

