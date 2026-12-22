"""Automated tests verifying experiment denominators, compliance, and statistical outputs."""
import json
import pandas as pd
from src import config


def test_experiment_assigned_user_denominators():
    exp = pd.read_csv(config.EXPERIMENT_CSV)
    users = pd.read_parquet(config.DATA_PROCESSED_DIR / "experiment_user_level.parquet")
    es = json.loads((config.DATA_PROCESSED_DIR / "experiment_summary.json").read_text(encoding="utf-8"))

    assert len(users) == len(exp) == 42000
    assert es["n_free_delivery"] == int((exp["experiment_group"] == "free_delivery").sum())
    assert es["n_control"] == int((exp["experiment_group"] == "control").sum())
    assert es["n_free_delivery"] + es["n_control"] == 42000


def test_experiment_treatment_compliance():
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    post_night = orders.loc[orders["is_since_launch"] & orders["is_night_order"]]
    fd_fees = post_night.loc[post_night["experiment_group"] == "free_delivery", "delivery_fee"].unique()
    ctrl_fees = post_night.loc[post_night["experiment_group"] == "control", "delivery_fee"].unique()
    assert list(fd_fees) == [0.0]
    assert list(ctrl_fees) == [25.0]


def test_experiment_results_file_integrity():
    res = pd.read_csv(config.REPORTS_DIR / "experiment_results.csv")
    assert len(res) >= 10
    assert res["p_value"].between(0, 1).all()
    assert (res["ci_95_low"] <= res["ci_95_high"]).all()

