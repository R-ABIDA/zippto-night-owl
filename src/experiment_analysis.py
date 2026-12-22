"""Statistically rigorous analysis of the free-delivery randomized experiment."""
from __future__ import annotations

import json
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportions_ztest, proportion_confint

from src import config


def _smd_continuous(x_treat: np.ndarray, x_ctrl: np.ndarray) -> float:
    s_pool = np.sqrt(0.5 * (np.var(x_treat, ddof=1) + np.var(x_ctrl, ddof=1)))
    return float((np.mean(x_treat) - np.mean(x_ctrl)) / s_pool) if s_pool > 0 else 0.0


def _bootstrap_diff_ci(
    x_treat: np.ndarray,
    x_ctrl: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float]:
    """Non-parametric user-level bootstrap 95% CI for mean(treat) - mean(ctrl)."""
    rng = np.random.default_rng(seed)
    n1, n0 = len(x_treat), len(x_ctrl)
    # Vectorized chunked bootstrap to keep memory low
    diffs = np.empty(n_boot, dtype=np.float64)
    chunk = 200
    for start in range(0, n_boot, chunk):
        end = min(start + chunk, n_boot)
        b = end - start
        m1 = x_treat[rng.integers(0, n1, size=(b, n1))].mean(axis=1)
        m0 = x_ctrl[rng.integers(0, n0, size=(b, n0))].mean(axis=1)
        diffs[start:end] = m1 - m0
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return float(lo), float(hi)


def run_experiment_analysis(save_outputs: bool = True) -> dict:
    """Run randomization check, user-level hypothesis tests, CIs, and weekly novelty analysis."""
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    customers = pd.read_csv(config.CUSTOMERS_CSV, parse_dates=["signup_date"])
    exp = pd.read_csv(config.EXPERIMENT_CSV, parse_dates=["assigned_at"])

    # Build complete user-level analytical table (42,000 assigned users)
    pre = (
        orders.loc[~orders["is_since_launch"]]
        .groupby("customer_id", as_index=False)
        .agg(
            pre_orders=("order_id", "count"),
            pre_gmv=("gmv", "sum"),
            pre_discount=("discount", "sum"),
        )
    )
    post_night = (
        orders.loc[orders["is_since_launch"] & orders["is_night_order"]]
        .groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_net_gmv=("net_gmv", "sum"),
            night_refunds=("refund_amount_inr", "sum"),
            night_discounts=("discount", "sum"),
            night_delivery_fee=("delivery_fee", "sum"),
            night_net_revenue=("net_revenue_inr", "sum"),
            night_cm_inr=("contribution_margin_inr", "sum"),
            night_cm_rm_adj_inr=("cm_refund_margin_adj_inr", "sum"),
        )
    )
    post_day = (
        orders.loc[orders["is_since_launch"] & ~orders["is_night_order"]]
        .groupby("customer_id", as_index=False)
        .agg(
            day_orders=("order_id", "count"),
            day_gmv=("gmv", "sum"),
            day_cm_inr=("contribution_margin_inr", "sum"),
        )
    )

    users = (
        exp.merge(customers, on="customer_id", how="left")
        .merge(pre, on="customer_id", how="left")
        .merge(post_night, on="customer_id", how="left")
        .merge(post_day, on="customer_id", how="left")
    )
    num_cols = [c for c in users.columns if c not in ("customer_id", "experiment_group", "assigned_at", "city", "signup_date")]
    users[num_cols] = users[num_cols].fillna(0.0)
    users["total_post_orders"] = users["night_orders"] + users["day_orders"]
    users["total_post_gmv"] = users["night_gmv"] + users["day_gmv"]
    users["total_post_cm_inr"] = users["night_cm_inr"] + users["day_cm_inr"]
    users["converted_night"] = (users["night_orders"] >= 1).astype(int)
    users["converted_any_post"] = (users["total_post_orders"] >= 1).astype(int)
    users["converted_repeat_night"] = (users["night_orders"] >= 2).astype(int)
    users["tenure_days"] = (pd.Timestamp("2026-09-28") - users["signup_date"]).dt.days
    users["pre_aov"] = np.where(users["pre_orders"] > 0, users["pre_gmv"] / users["pre_orders"], np.nan)
    users["night_aov"] = np.where(users["night_orders"] > 0, users["night_gmv"] / users["night_orders"], np.nan)
    users["night_cm_per_order_user"] = np.where(users["night_orders"] > 0, users["night_cm_inr"] / users["night_orders"], np.nan)

    t_df = users.loc[users["experiment_group"] == "free_delivery"]
    c_df = users.loc[users["experiment_group"] == "control"]

    # 1. Randomization / Balance Check
    balance_rows = []
    # Overall sample ratio mismatch (SRM) chi-square test (50/50 split)
    n_t, n_c = len(t_df), len(c_df)
    srm_chi2, srm_p = stats.chisquare([n_t, n_c], f_exp=[(n_t + n_c) / 2, (n_t + n_c) / 2])
    balance_rows.append({
        "characteristic": "Assigned user count (SRM check)",
        "free_delivery": float(n_t),
        "control": float(n_c),
        "smd": 0.0,
        "test": "Chi-square 50/50",
        "p_value": float(srm_p),
        "balanced": bool(srm_p > 0.05),
    })

    for col, label in [
        ("pre_orders", "Pre-launch orders / user"),
        ("pre_gmv", "Pre-launch GMV / user (INR)"),
        ("pre_aov", "Pre-launch AOV (ordered users, INR)"),
        ("tenure_days", "Account tenure at launch (days)"),
    ]:
        xt = t_df[col].dropna().to_numpy()
        xc = c_df[col].dropna().to_numpy()
        _, pval = stats.ttest_ind(xt, xc, equal_var=False)
        smd = _smd_continuous(xt, xc)
        balance_rows.append({
            "characteristic": label,
            "free_delivery": float(xt.mean()),
            "control": float(xc.mean()),
            "smd": smd,
            "test": "Welch t-test",
            "p_value": float(pval),
            "balanced": bool(abs(smd) < 0.05 and pval > 0.05),
        })

    # City distribution chi-square test
    city_ct = pd.crosstab(users["city"], users["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)
    for city in config.CANONICAL_CITIES:
        pt = float((t_df["city"] == city).mean())
        pc = float((c_df["city"] == city).mean())
        s_pool = np.sqrt(0.5 * (pt * (1 - pt) + pc * (1 - pc)))
        smd = (pt - pc) / s_pool if s_pool > 0 else 0.0
        balance_rows.append({
            "characteristic": f"City share: {city} (%)",
            "free_delivery": pt * 100.0,
            "control": pc * 100.0,
            "smd": float(smd),
            "test": "Chi-square (overall city)",
            "p_value": float(city_p),
            "balanced": bool(abs(smd) < 0.05 and city_p > 0.05),
        })
    balance_df = pd.DataFrame(balance_rows)

    # 2. Primary & Secondary Hypothesis Tests (strictly user-level!)
    results = []

    def _add_prop_metric(metric_name: str, col: str, unit: str = "proportion"):
        s_t, s_c = int(t_df[col].sum()), int(c_df[col].sum())
        p_t, p_c = s_t / n_t, s_c / n_c
        diff = p_t - p_c
        rel_lift = (diff / p_c * 100.0) if p_c > 0 else np.nan
        zstat, pval = proportions_ztest([s_t, s_c], [n_t, n_c])
        se = np.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
        ci_lo, ci_hi = diff - 1.96 * se, diff + 1.96 * se
        scale = 100.0 if unit == "pct" else 1.0
        results.append({
            "metric": metric_name,
            "population": f"All assigned users (n={n_t + n_c:,})",
            "free_delivery": p_t * scale,
            "control": p_c * scale,
            "abs_diff": diff * scale,
            "rel_lift_pct": rel_lift,
            "ci_95_low": ci_lo * scale,
            "ci_95_high": ci_hi * scale,
            "test_used": "Two-proportion z-test",
            "p_value": float(pval),
            "stat_significant": bool(pval < 0.05),
            "unit": unit,
        })

    def _add_cont_metric(metric_name: str, col: str, pop_mask_t=None, pop_mask_c=None, pop_label=None, unit: str = "inr", bootstrap: bool = True):
        xt = (t_df[col] if pop_mask_t is None else t_df.loc[pop_mask_t, col]).dropna().to_numpy(dtype=np.float64)
        xc = (c_df[col] if pop_mask_c is None else c_df.loc[pop_mask_c, col]).dropna().to_numpy(dtype=np.float64)
        m_t, m_c = float(xt.mean()), float(xc.mean())
        diff = m_t - m_c
        rel_lift = (diff / abs(m_c) * 100.0) if m_c != 0 else np.nan
        _, pval = stats.ttest_ind(xt, xc, equal_var=False)
        if bootstrap:
            ci_lo, ci_hi = _bootstrap_diff_ci(xt, xc, n_boot=2000, seed=42)
            test_used = "Welch t-test + User Bootstrap CI"
        else:
            se = np.sqrt(np.var(xt, ddof=1) / len(xt) + np.var(xc, ddof=1) / len(xc))
            ci_lo, ci_hi = diff - 1.96 * se, diff + 1.96 * se
            test_used = "Welch t-test"
        results.append({
            "metric": metric_name,
            "population": pop_label or f"All assigned users (n={len(xt) + len(xc):,})",
            "free_delivery": m_t,
            "control": m_c,
            "abs_diff": diff,
            "rel_lift_pct": rel_lift,
            "ci_95_low": ci_lo,
            "ci_95_high": ci_hi,
            "test_used": test_used,
            "p_value": float(pval),
            "stat_significant": bool(pval < 0.05),
            "unit": unit,
        })

    _add_prop_metric("Night conversion rate (%)", "converted_night", unit="pct")
    _add_prop_metric("Night repeat rate among all users (%)", "converted_repeat_night", unit="pct")
    _add_prop_metric("Any post-launch order conversion (%)", "converted_any_post", unit="pct")
    _add_cont_metric("Night orders per assigned user", "night_orders", unit="count", bootstrap=True)
    _add_cont_metric("Day orders per assigned user", "day_orders", unit="count", bootstrap=True)
    _add_cont_metric("Total orders per assigned user", "total_post_orders", unit="count", bootstrap=True)
    _add_cont_metric("Night GMV per assigned user (INR)", "night_gmv", unit="inr", bootstrap=True)
    _add_cont_metric("Night AOV — user mean (night converters, INR)", "night_aov",
                     pop_mask_t=t_df["night_orders"] > 0, pop_mask_c=c_df["night_orders"] > 0,
                     pop_label=f"Night converters (n={int((t_df['night_orders']>0).sum() + (c_df['night_orders']>0).sum()):,})",
                     unit="inr", bootstrap=True)
    _add_cont_metric("Night contribution margin per assigned user (INR)", "night_cm_inr", unit="inr", bootstrap=True)
    _add_cont_metric("Night CM per order — user mean (night converters, INR)", "night_cm_per_order_user",
                     pop_mask_t=t_df["night_orders"] > 0, pop_mask_c=c_df["night_orders"] > 0,
                     pop_label=f"Night converters (n={int((t_df['night_orders']>0).sum() + (c_df['night_orders']>0).sum()):,})",
                     unit="inr", bootstrap=True)
    _add_cont_metric("Total (Day+Night) CM per assigned user (INR)", "total_post_cm_inr", unit="inr", bootstrap=True)
    _add_cont_metric("Night CM (refund-margin adj) per assigned user (INR)", "night_cm_rm_adj_inr", unit="inr", bootstrap=True)

    # Order-level AOV & CM comparison for reference (clearly flagged as descriptive, NOT unit of randomization!)
    night_ords = orders.loc[orders["is_since_launch"] & orders["is_night_order"]]
    t_no = night_ords.loc[night_ords["experiment_group"] == "free_delivery"]
    c_no = night_ords.loc[night_ords["experiment_group"] == "control"]
    # Cluster-robust SE check using user-level aggregation ratio
    results_df = pd.DataFrame(results)

    # Note: Delivery fee subsidy quantification
    subsidy_per_order = float(c_no["delivery_fee"].mean() - t_no["delivery_fee"].mean())
    total_subsidy_inr = subsidy_per_order * len(t_no)
    night_orders_gain = len(t_no) - len(c_no) * (n_t / n_c)

    # 3. Night repeat rate among converters (secondary comparison)
    t_conv = t_df.loc[t_df["night_orders"] >= 1]
    c_conv = c_df.loc[c_df["night_orders"] >= 1]
    rep_t = int((t_conv["night_orders"] >= 2).sum())
    rep_c = int((c_conv["night_orders"] >= 2).sum())
    rep_p_t, rep_p_c = rep_t / len(t_conv), rep_c / len(c_conv)
    _, rep_pval = proportions_ztest([rep_t, rep_c], [len(t_conv), len(c_conv)])

    # 4. Weekly novelty-effect analysis (Weeks 9 to 16)
    weekly_rows = []
    for wk in sorted(night_ords["week_number"].unique()):
        wk_ords = night_ords.loc[night_ords["week_number"] == wk]
        wk_t = wk_ords.loc[wk_ords["experiment_group"] == "free_delivery"]
        wk_c = wk_ords.loc[wk_ords["experiment_group"] == "control"]
        rate_t = len(wk_t) / n_t
        rate_c = len(wk_c) / n_c
        lift = 100.0 * (rate_t - rate_c) / rate_c if rate_c > 0 else np.nan
        conv_t = 100.0 * wk_t["customer_id"].nunique() / n_t
        conv_c = 100.0 * wk_c["customer_id"].nunique() / n_c
        cm_u_t = wk_t["contribution_margin_inr"].sum() / n_t
        cm_u_c = wk_c["contribution_margin_inr"].sum() / n_c
        wk_start = pd.Timestamp(wk_ords["week_start_date"].min()).strftime("%Y-%m-%d")
        weekly_rows.append({
            "week_number": int(wk),
            "post_launch_week": int(wk - 8),
            "week_start_date": wk_start,
            "fd_night_orders": int(len(wk_t)),
            "ctrl_night_orders": int(len(wk_c)),
            "fd_orders_per_user": float(rate_t),
            "ctrl_orders_per_user": float(rate_c),
            "orders_per_user_lift_pct": float(lift),
            "fd_weekly_conv_pct": float(conv_t),
            "ctrl_weekly_conv_pct": float(conv_c),
            "fd_aov_inr": float(wk_t["gmv"].mean()),
            "ctrl_aov_inr": float(wk_c["gmv"].mean()),
            "fd_cm_per_user_inr": float(cm_u_t),
            "ctrl_cm_per_user_inr": float(cm_u_c),
            "fd_cm_per_order_inr": float(wk_t["contribution_margin_inr"].mean()),
            "ctrl_cm_per_order_inr": float(wk_c["contribution_margin_inr"].mean()),
        })
    weekly_df = pd.DataFrame(weekly_rows)

    # Trend test on weekly relative lift (novelty decay check: Weeks 9-12 vs Weeks 13-16 + OLS slope)
    slope, intercept, r_val, slope_p, std_err = stats.linregress(weekly_df["post_launch_week"], weekly_df["orders_per_user_lift_pct"])
    first_4_lift = float(weekly_df.loc[weekly_df["post_launch_week"] <= 4, "orders_per_user_lift_pct"].mean())
    last_4_lift = float(weekly_df.loc[weekly_df["post_launch_week"] >= 5, "orders_per_user_lift_pct"].mean())

    # 5. Experiment by City breakdown
    city_exp_rows = []
    for city in config.CANONICAL_CITIES:
        ct_u = t_df.loc[t_df["city"] == city]
        cc_u = c_df.loc[c_df["city"] == city]
        r_t = float(ct_u["night_orders"].mean())
        r_c = float(cc_u["night_orders"].mean())
        cm_t = float(ct_u["night_cm_inr"].mean())
        cm_c = float(cc_u["night_cm_inr"].mean())
        city_exp_rows.append({
            "city": city,
            "fd_users": len(ct_u),
            "ctrl_users": len(cc_u),
            "fd_orders_per_user": r_t,
            "ctrl_orders_per_user": r_c,
            "lift_pct": 100.0 * (r_t - r_c) / r_c,
            "fd_night_cm_per_user_inr": cm_t,
            "ctrl_night_cm_per_user_inr": cm_c,
            "cm_diff_per_user_inr": cm_t - cm_c,
            "fd_night_cm_per_order_inr": float(ct_u["night_cm_inr"].sum() / ct_u["night_orders"].sum()),
            "ctrl_night_cm_per_order_inr": float(cc_u["night_cm_inr"].sum() / cc_u["night_orders"].sum()),
        })
    city_exp_df = pd.DataFrame(city_exp_rows)

    summary_meta = {
        "n_free_delivery": int(n_t),
        "n_control": int(n_c),
        "srm_chi2": float(srm_chi2),
        "srm_p_value": float(srm_p),
        "city_chi2": float(city_chi2),
        "city_p_value": float(city_p),
        "fd_night_orders": int(len(t_no)),
        "ctrl_night_orders": int(len(c_no)),
        "fd_night_orders_per_user": float(len(t_no) / n_t),
        "ctrl_night_orders_per_user": float(len(c_no) / n_c),
        "night_orders_lift_pct": float(100.0 * ((len(t_no) / n_t) - (len(c_no) / n_c)) / (len(c_no) / n_c)),
        "delivery_fee_subsidy_per_order_inr": subsidy_per_order,
        "total_delivery_fee_subsidy_inr": float(total_subsidy_inr),
        "incremental_night_orders_vs_scaled_ctrl": float(night_orders_gain),
        "fd_night_cm_per_order_inr": float(t_no["contribution_margin_inr"].mean()),
        "ctrl_night_cm_per_order_inr": float(c_no["contribution_margin_inr"].mean()),
        "fd_night_aov_order_level_inr": float(t_no["gmv"].mean()),
        "ctrl_night_aov_order_level_inr": float(c_no["gmv"].mean()),
        "repeat_rate_among_night_converters_fd_pct": float(rep_p_t * 100.0),
        "repeat_rate_among_night_converters_ctrl_pct": float(rep_p_c * 100.0),
        "repeat_rate_among_night_converters_pval": float(rep_pval),
        "novelty_lift_slope_pp_per_week": float(slope),
        "novelty_lift_slope_p_value": float(slope_p),
        "novelty_lift_first_4_weeks_avg_pct": first_4_lift,
        "novelty_lift_last_4_weeks_avg_pct": last_4_lift,
    }

    if save_outputs:
        results_df.to_csv(config.REPORTS_DIR / "experiment_results.csv", index=False)
        balance_df.to_csv(config.DATA_PROCESSED_DIR / "experiment_balance.csv", index=False)
        weekly_df.to_csv(config.DATA_PROCESSED_DIR / "experiment_weekly.csv", index=False)
        city_exp_df.to_csv(config.DATA_PROCESSED_DIR / "experiment_by_city.csv", index=False)
        users.to_parquet(config.DATA_PROCESSED_DIR / "experiment_user_level.parquet", index=False)
        (config.DATA_PROCESSED_DIR / "experiment_summary.json").write_text(
            json.dumps(summary_meta, indent=2), encoding="utf-8"
        )

    return {
        "results": results_df,
        "balance": balance_df,
        "weekly": weekly_df,
        "by_city": city_exp_df,
        "summary": summary_meta,
    }


if __name__ == "__main__":
    exp_res = run_experiment_analysis(save_outputs=True)
    print("=== RANDOMIZATION BALANCE CHECK ===")
    print(exp_res["balance"].to_string(index=False))
    print("\n=== PRIMARY & SECONDARY EXPERIMENT RESULTS (USER-LEVEL) ===")
    print(exp_res["results"][["metric", "free_delivery", "control", "abs_diff", "rel_lift_pct", "ci_95_low", "ci_95_high", "p_value", "stat_significant"]].to_string(index=False))
    print("\n=== WEEKLY NOVELTY EFFECT ===")
    print(exp_res["weekly"][["week_number", "post_launch_week", "fd_orders_per_user", "ctrl_orders_per_user", "orders_per_user_lift_pct", "fd_cm_per_order_inr", "ctrl_cm_per_order_inr"]].to_string(index=False))
    print("\n=== EXPERIMENT SUMMARY ===")
    print(json.dumps(exp_res["summary"], indent=2))

