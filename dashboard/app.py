"""Zippto Night Owl — Interactive Business Intelligence Dashboard (Streamlit)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Ensure project root is importable when running via `streamlit run dashboard/app.py`
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config
from src.bootstrap_data import ensure_dashboard_data
from src.db import get_db_status
from dashboard import charts, components as ui

st.set_page_config(
    page_title="Zippto Night Owl — Business Intelligence",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)
ui.inject_theme()

st.markdown("""
<style>
/* Sidebar background colour only */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #1E2E4B, #25385D) !important;
}
/* Always show date text in black */
div[data-testid="stDateInput"] input {
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
    opacity: 1 !important;
    background-color: #FFFFFF !important;
    caret-color: #000000 !important;
}

/* Keep text black when clicking or focusing */
div[data-testid="stDateInput"] input:focus {
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
    background-color: #FFFFFF !important;
}

/* Date text segments */
div[data-testid="stDateInput"] input::-webkit-datetime-edit,
div[data-testid="stDateInput"] input::-webkit-datetime-edit-day-field,
div[data-testid="stDateInput"] input::-webkit-datetime-edit-month-field,
div[data-testid="stDateInput"] input::-webkit-datetime-edit-year-field {
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
}

/* Sidebar headings and text in white */
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] .stCaption {
    color: #FFFFFF !important;
}

/* Navigation radio labels */
[data-testid="stSidebar"] div[role="radiogroup"] label {
    color: #FFFFFF !important;
}

/* Fix excessive vertical spacing in sidebar */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: 0.5rem !important;
    justify-content: flex-start !important;
}

/* Reduce spacing below the sidebar title and caption */
[data-testid="stSidebar"] h2 {
    margin-bottom: 0.2rem !important;
}

[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
    margin-bottom: 0 !important;
}

/* Reduce spacing around navigation heading */
[data-testid="stSidebar"] [data-testid="stRadio"] {
    margin-top: 0 !important;
}

/* Sidebar filter labels */
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] {
    color: #FFFFFF !important;
}

/* =====================================
   REDUCE TOP EMPTY SPACE — SIDEBAR
===================================== */
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    padding-top: 0rem !important;
}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: 0.2rem !important;
    padding-top: 0rem !important;
}

/* =====================================
   REDUCE TOP EMPTY SPACE — MAIN DASHBOARD
===================================== */
[data-testid="stMainBlockContainer"] {
    padding-top: 0.5rem !important;
    margin-top: 0rem !important;
}

[data-testid="stAppViewBlockContainer"] {
    padding-top: 0.5rem !important;
}

/* Remove extra space before the first dashboard element */
[data-testid="stMainBlockContainer"] > div:first-child {
    margin-top: 0rem !important;
    padding-top: 0rem !important;
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner="Loading analytical dataset...")
def load_all() -> dict:
    try:
        data_source = ensure_dashboard_data(st.secrets if hasattr(st, "secrets") else None)
    except Exception as exc:
        st.error(str(exc))
        st.stop()
    p = config.DATA_PROCESSED_DIR
    r = config.REPORTS_DIR
    return {
        "data_source": data_source,
        "orders": pd.read_parquet(p / "analytical_orders.parquet"),
        "store_nights": pd.read_parquet(p / "store_night_calendar.parquet"),
        "exp_users": pd.read_parquet(p / "experiment_user_level.parquet"),
        "exp_results": pd.read_csv(r / "experiment_results.csv"),
        "exp_balance": pd.read_csv(p / "experiment_balance.csv"),
        "exp_weekly": pd.read_csv(p / "experiment_weekly.csv"),
        "exp_city": pd.read_csv(p / "experiment_by_city.csv"),
        "exp_summary": json.loads((p / "experiment_summary.json").read_text(encoding="utf-8")),
        "dq_report": pd.read_csv(r / "data_quality_report.csv"),
        "city_audit": pd.read_csv(p / "city_normalization_audit.csv"),
        "cleaning_summary": json.loads((p / "cleaning_summary.json").read_text(encoding="utf-8")),
        "validation_summary": json.loads((p / "validation_summary.json").read_text(encoding="utf-8")),
        "business_answers": pd.read_csv(r / "business_answers.csv"),
        "bonus_daytime": pd.read_csv(p / "bonus_daytime_behavior.csv"),
        "fc_hist": pd.read_csv(p / "forecast_history_daily.csv", parse_dates=["date"]),
        "fc_future": pd.read_csv(p / "forecast_future_daily.csv", parse_dates=["date"]),
        "fc_weekly": pd.read_csv(p / "forecast_future_weekly.csv"),
        "fc_models": pd.read_csv(p / "forecast_model_comparison.csv"),
        "fc_summary": json.loads((p / "forecast_summary.json").read_text(encoding="utf-8")),
    }


data = load_all()
orders_full = data["orders"]
sn_full = data["store_nights"]

# =============================================================================
# SIDEBAR NAVIGATION & GLOBAL FILTERS
# =============================================================================
with st.sidebar:
    st.markdown("## 🦉 Zippto Night Owl")
    st.caption("Late-Night Delivery Economics & Experiment Analytics")
    st.markdown("---")
    page = st.radio(
        "Navigation",
        [
            "Executive Overview",
            "Night vs Day Analysis",
            "Unit Economics",
            "City Performance",
            "Customer Analytics",
            "Experiment Analysis",
            "Forecast & Ask the Data",
            "Data Quality & Audit",
        ],
    )
    st.markdown("---")
    st.markdown("### Global Filters")

    sel_cities = st.multiselect("City", config.CANONICAL_CITIES, default=config.CANONICAL_CITIES)
    min_d = orders_full["order_date_ist"].min().date()
    max_d = orders_full["order_date_ist"].max().date()
    date_range = st.date_input("Date Range (IST)", value=(min_d, max_d), min_value=min_d, max_value=max_d)

    all_weeks = sorted(orders_full["week_number"].unique().tolist())
    sel_weeks = st.multiselect("Week Number", all_weeks, default=all_weeks)

    avail_bands = [b for b in config.HOUR_BAND_ORDER if b in orders_full["hour_band"].unique()]
    sel_bands = st.multiselect("Hour Band (IST)", avail_bands, default=avail_bands)

    sel_dn = st.multiselect("Period (Night / Day)", ["Night", "Day"], default=["Night", "Day"])
    sel_exp = st.multiselect("Experiment Group", ["free_delivery", "control"], default=["free_delivery", "control"])

    st.markdown("---")
    db_info = get_db_status()
    st.caption(f"DB Backend: **{db_info['label']}**")
    st.caption(f"Data Loading: **{data['data_source']}**")
    st.caption("Data: Zippto Night Owl v1.1 (16 weeks: Aug 3 – Nov 22, 2026)")

   
# Apply sidebar filters
if isinstance(date_range, tuple) and len(date_range) == 2:
    d_start, d_end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    d_start, d_end = pd.Timestamp(min_d), pd.Timestamp(max_d)

mask = (
    orders_full["city"].isin(sel_cities)
    & orders_full["order_date_ist"].between(d_start, d_end)
    & orders_full["week_number"].isin(sel_weeks)
    & orders_full["hour_band"].isin(sel_bands)
    & orders_full["day_or_night"].isin(sel_dn)
    & orders_full["experiment_group"].isin(sel_exp)
)
df = orders_full.loc[mask].copy()
post_df = df.loc[df["is_since_launch"]].copy()
sn_filt = sn_full.loc[
    sn_full["city"].isin(sel_cities)
    & sn_full["night_date"].between(d_start, d_end)
    & sn_full["week_number"].isin(sel_weeks)
].copy()

if len(df) == 0:
    st.warning("No orders match the current sidebar filter selection. Please broaden your filters.")
    st.stop()


def _agg(d: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = d.groupby(cols, as_index=False).agg(
        orders=("order_id", "count"),
        unique_customers=("customer_id", "nunique"),
        gmv_inr=("gmv", "sum"),
        refunds_inr=("refund_amount_inr", "sum"),
        net_gmv_inr=("net_gmv", "sum"),
        discounts_inr=("discount", "sum"),
        delivery_fees_inr=("delivery_fee", "sum"),
        net_revenue_inr=("net_revenue_inr", "sum"),
        rider_cost_inr=("rider_cost_inr", "sum"),
        packaging_cost_inr=("packaging_cost_inr", "sum"),
        night_store_cost_inr=("night_store_cost_alloc_inr", "sum"),
        total_cm_inr=("contribution_margin_inr", "sum"),
        on_time_orders=("is_on_time", "sum"),
        profitable_orders=("is_profitable", "sum"),
    )
    out["aov_gmv_inr"] = out["gmv_inr"] / out["orders"]
    out["cm_per_order_inr"] = out["total_cm_inr"] / out["orders"]
    out["on_time_pct"] = 100.0 * out["on_time_orders"] / out["orders"]
    out["refund_rate_pct"] = 100.0 * out["refunds_inr"] / out["gmv_inr"]
    out["pct_profitable"] = 100.0 * out["profitable_orders"] / out["orders"]
    return out


# Helper CSV export
def _download_btn(frame: pd.DataFrame, filename: str, label: str = "Download Filtered Data (CSV)") -> None:
    st.download_button(
        label=label,
        data=frame.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
    )


# =============================================================================
# PAGE 1: EXECUTIVE OVERVIEW
# =============================================================================
if page == "Executive Overview":
    ui.render_header(
        "ZIPPTO NIGHT OWL — BUSINESS INTELLIGENCE",
        "Late-Night Delivery Economics & Customer Behavior Analytics  |  Filtered scope updates all KPIs & charts",
    )

    total_ord = len(df)
    gmv = df["gmv"].sum()
    net_gmv = df["net_gmv"].sum()
    aov = df["gmv"].mean()
    cm_ord = df["contribution_margin_inr"].mean()
    cm_tot = df["contribution_margin_inr"].sum()
    on_time = 100.0 * df["is_on_time"].mean()

    base_post = post_df if len(post_df) > 0 else df
    night_share = 100.0 * base_post["is_night_order"].mean()
    night_cust = base_post.loc[base_post["is_night_order"]].groupby("customer_id").size()
    repeat_rate = 100.0 * (night_cust >= 2).mean() if len(night_cust) > 0 else 0.0

    ui.render_kpi_row([
        ("Total Delivered Orders", f"{total_ord:,}", f"Post-launch: {len(post_df):,}", "neutral"),
        ("Total GMV", ui.fmt_inr_compact(gmv), f"Refunds: {ui.fmt_inr_compact(df['refund_amount_inr'].sum())}", "neutral"),
        ("Net GMV", ui.fmt_inr_compact(net_gmv), f"Refund rate: {100*df['refund_amount_inr'].sum()/gmv:.2f}%", "neutral"),
        ("Average Order Value", ui.fmt_inr(aov, 2), f"Net Rev/ord: {ui.fmt_inr(df['net_revenue_inr'].mean(), 2)}", "neutral"),
    ])
    st.write("")
    ui.render_kpi_row([
        ("Contribution Margin / Order", ui.fmt_inr(cm_ord, 2), f"Total: {ui.fmt_inr_compact(cm_tot)}", "positive" if cm_ord >= 0 else "negative"),
        ("Night Order Share", f"{night_share:.2f}%", f"{int(base_post['is_night_order'].sum()):,} night orders", "neutral"),
        ("On-Time Delivery", f"{on_time:.2f}%", f"Avg delivery: {df['delivered_minutes'].mean():.1f} min", "positive" if on_time >= 80 else "neutral"),
        ("Night Repeat Rate", f"{repeat_rate:.2f}%", f"{len(night_cust):,} night customers", "positive" if repeat_rate >= 50 else "neutral"),
    ])

    es = data["exp_summary"]
    ew = data["exp_weekly"]
    w_first = ew.sort_values("week_number").iloc[0]
    w_last = ew.sort_values("week_number").iloc[-1]
    night_post = post_df.loc[post_df["is_night_order"]] if len(post_df) else pd.DataFrame()
    if len(night_post):
        n_cm_ord = night_post["contribution_margin_inr"].mean()
        n_cm_tot = night_post["contribution_margin_inr"].sum()
        c_loss = night_post.groupby("city")["contribution_margin_inr"].sum()
        neg_total = c_loss.loc[c_loss < 0].sum()
        hg_loss = c_loss.reindex(["Hyderabad", "Gurugram"]).fillna(0).sum()
        hg_share = (100.0 * hg_loss / neg_total) if neg_total < 0 else 0.0
        tone_cls = "callout-neg" if n_cm_ord < 0 else "callout-pos"
        st.markdown(
            f'<div class="callout-box {tone_cls}"><strong>CFO Decision Preview (Continue Selectively &amp; End Free Delivery):</strong> '
            f'Filtered night orders (00:00–03:59 IST) average <strong>{ui.fmt_inr(n_cm_ord, 2)}/order</strong> '
            f'({ui.fmt_inr_compact(n_cm_tot)} total across {len(night_post):,} orders). '
            f'Hyderabad &amp; Gurugram represent <strong>{hg_share:.1f}%</strong> of negative night contribution in this slice. '
            f'Overall experiment free-delivery lift decayed from <strong>{w_first["orders_per_user_lift_pct"]:+.1f}% (Wk {int(w_first["week_number"])})</strong> '
            f'to <strong>{w_last["orders_per_user_lift_pct"]:+.2f}% (Wk {int(w_last["week_number"])})</strong> while burning '
            f'<strong>{ui.fmt_inr_compact(es["total_delivery_fee_subsidy_inr"])}</strong> in subsidies.</div>',
            unsafe_allow_html=True,
        )

    weekly = _agg(df, ["week_number", "day_or_night"])
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(charts.chart_weekly_orders(weekly), use_container_width=True)
    with c2:
        st.plotly_chart(charts.chart_weekly_cm(weekly), use_container_width=True)

    c3, c4 = st.columns(2)
    city_tbl = _agg(base_post, ["city"]).sort_values("net_gmv_inr", ascending=False)
    with c3:
        st.plotly_chart(
            charts.chart_city_comparison(city_tbl, "net_gmv_inr", "Net GMV by City (₹)", "Net GMV (₹)"),
            use_container_width=True,
        )
    with c4:
        st.plotly_chart(
            charts.chart_city_comparison(city_tbl, "cm_per_order_inr", "Overall Contribution Margin / Order by City (₹)", "₹ / Order", color_by_sign=True),
            use_container_width=True,
        )

    st.markdown('<div class="section-title">12 Mandatory Business Questions Summary</div>', unsafe_allow_html=True)
    st.dataframe(data["business_answers"][["question_id", "question", "answer", "validation_status"]], use_container_width=True, hide_index=True)
    _download_btn(df.head(50000), "zippto_filtered_orders_sample.csv", "Download Filtered Orders CSV (up to 50k rows)")


# =============================================================================
# PAGE 2: NIGHT VS DAY ANALYSIS
# =============================================================================
elif page == "Night vs Day Analysis":
    ui.render_header("Night vs Day Operational & Economic Comparison", "Comparing 00:00–03:59 IST (Night) against all other operating hours (Day)")
    scope = post_df if len(post_df) > 0 else df
    nd = _agg(scope, ["day_or_night"]).sort_values("day_or_night", ascending=False)

    if len(nd) == 2:
        rn = nd.loc[nd["day_or_night"] == "Night"].iloc[0]
        rd = nd.loc[nd["day_or_night"] == "Day"].iloc[0]
        ui.render_kpi_row([
            ("Night Orders", f"{int(rn['orders']):,}", f"Day: {int(rd['orders']):,}", "neutral"),
            ("Night AOV", ui.fmt_inr(rn["aov_gmv_inr"], 2), f"Day: {ui.fmt_inr(rd['aov_gmv_inr'], 2)}", "negative"),
            ("Night On-Time %", f"{rn['on_time_pct']:.2f}%", f"Day: {rd['on_time_pct']:.2f}%", "positive" if rn["on_time_pct"] >= rd["on_time_pct"] else "negative"),
            ("Night Refund Rate", f"{rn['refund_rate_pct']:.2f}%", f"Day: {rd['refund_rate_pct']:.2f}%", "negative" if rn["refund_rate_pct"] > rd["refund_rate_pct"] else "positive"),
        ])

    hourly = _agg(scope, ["order_hour", "hour_band", "day_or_night"]).sort_values("order_hour")
    fig_vol, fig_cm = charts.chart_hourly_volume_and_margin(hourly)
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(fig_vol, use_container_width=True)
    with c2:
        st.plotly_chart(fig_cm, use_container_width=True)

    st.markdown('<div class="section-title">Night vs Day Summary Table</div>', unsafe_allow_html=True)
    st.dataframe(nd[["day_or_night", "orders", "gmv_inr", "refunds_inr", "net_gmv_inr", "aov_gmv_inr", "on_time_pct", "refund_rate_pct", "cm_per_order_inr", "total_cm_inr", "pct_profitable"]], use_container_width=True, hide_index=True)
    _download_btn(hourly, "zippto_hourly_filtered.csv", "Download Hourly Metrics CSV")


# =============================================================================
# PAGE 3: UNIT ECONOMICS
# =============================================================================
elif page == "Unit Economics":
    ui.render_header("Unit Economics & Profitability Waterfall", "Exact cost_sheet.json model with complete store-night cost allocation")
    scope = post_df if len(post_df) > 0 else df

    def _build_wf(d: pd.DataFrame, period: str) -> pd.DataFrame:
        sub = d.loc[d["day_or_night"] == period]
        if len(sub) == 0:
            return pd.DataFrame()
        n = len(sub)
        gmv, disc, fee = sub["gmv"].sum(), sub["discount"].sum(), sub["delivery_fee"].sum()
        nr, rider, pkg, sn_c, cm = (
            sub["net_revenue_inr"].sum(), sub["rider_cost_inr"].sum(),
            sub["packaging_cost_inr"].sum(), sub["night_store_cost_alloc_inr"].sum(),
            sub["contribution_margin_inr"].sum(),
        )
        return pd.DataFrame([
            {"period": period, "step": "GMV", "per_order_inr": gmv / n, "kind": "total"},
            {"period": period, "step": "Discounts", "per_order_inr": -disc / n, "kind": "relative"},
            {"period": period, "step": "COGS (78%)", "per_order_inr": -0.78 * (gmv - disc) / n, "kind": "relative"},
            {"period": period, "step": "Delivery Fee", "per_order_inr": fee / n, "kind": "relative"},
            {"period": period, "step": "Net Revenue", "per_order_inr": nr / n, "kind": "subtotal"},
            {"period": period, "step": "Rider Cost", "per_order_inr": -rider / n, "kind": "relative"},
            {"period": period, "step": "Packaging", "per_order_inr": -pkg / n, "kind": "relative"},
            {"period": period, "step": "Night Store", "per_order_inr": -sn_c / n, "kind": "relative"},
            {"period": period, "step": "CM / Order", "per_order_inr": cm / n, "kind": "total"},
        ])

    wf_period = st.radio("Select Waterfall View", ["Night", "Day"], horizontal=True)
    wf_df = _build_wf(scope, wf_period)
    if len(wf_df) > 0:
        st.plotly_chart(charts.chart_waterfall(wf_df, wf_period), use_container_width=True)
    else:
        st.info(f"No {wf_period} orders in current filter selection.")

    chb = _agg(scope, ["city", "hour_band"])
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.plotly_chart(charts.chart_city_hour_heatmap(chb), use_container_width=True)
    with c2:
        st.markdown('<div class="section-title">Refund Sensitivity Check (Post-Launch Night)</div>', unsafe_allow_html=True)
        ns = scope.loc[scope["is_night_order"]]
        if len(ns) > 0:
            sens = pd.DataFrame([
                {"Scenario": "Primary (cost_sheet.json exact)", "CM / Order (₹)": round(ns["contribution_margin_inr"].mean(), 2), "Total CM (₹)": round(ns["contribution_margin_inr"].sum(), 0)},
                {"Scenario": "Refund Margin Adj (0.22×refund)", "CM / Order (₹)": round(ns["cm_refund_margin_adj_inr"].mean(), 2), "Total CM (₹)": round(ns["cm_refund_margin_adj_inr"].sum(), 0)},
                {"Scenario": "Full Refund Loss (1.00×refund)", "CM / Order (₹)": round(ns["cm_full_refund_adj_inr"].mean(), 2), "Total CM (₹)": round(ns["cm_full_refund_adj_inr"].sum(), 0)},
            ])
            st.dataframe(sens, use_container_width=True, hide_index=True)

        st.markdown('<div class="section-title">Store-Night Calendar Reconciliation</div>', unsafe_allow_html=True)
        sn_metrics = pd.DataFrame([{
            "Store-Nights": len(sn_filt),
            "Zero-Order Nights": int(sn_filt["is_zero_order_night"].sum()),
            "Total Fixed Cost (₹)": round(sn_filt["store_night_cost_inr"].sum(), 0),
            "Unused Cost (₹)": round(sn_filt["unused_store_night_cost_inr"].sum(), 0),
            "Avg Orders/Store-Night": round(sn_filt["night_orders"].mean(), 2) if len(sn_filt) else 0,
        }])
        st.dataframe(sn_metrics, use_container_width=True, hide_index=True)

    _download_btn(chb, "zippto_city_hour_band_economics.csv", "Download Unit Economics CSV")


# =============================================================================
# PAGE 4: CITY PERFORMANCE
# =============================================================================
elif page == "City Performance":
    ui.render_header("Four-City Performance Comparison", "Evaluating scale, basket economics, refund rates, and night profitability across cities")
    scope = post_df if len(post_df) > 0 else df
    city_all = _agg(scope, ["city"]).sort_values("net_gmv_inr", ascending=False)
    city_all["night_share_pct"] = city_all["city"].map(scope.groupby("city")["is_night_order"].mean().mul(100.0))

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(charts.chart_city_comparison(city_all, "net_gmv_inr", "Net GMV by City (₹)", "Net GMV (₹)"), use_container_width=True)
    with c2:
        ns = scope.loc[scope["is_night_order"]]
        if len(ns) > 0:
            city_n = _agg(ns, ["city"]).sort_values("cm_per_order_inr")
            st.plotly_chart(charts.chart_city_comparison(city_n, "cm_per_order_inr", "Night Contribution Margin / Order by City (₹)", "₹ / Order", color_by_sign=True), use_container_width=True)
        else:
            st.info("No night orders in current filter.")

    st.markdown('<div class="section-title">City Scorecards</div>', unsafe_allow_html=True)
    st.dataframe(city_all[["city", "orders", "gmv_inr", "net_gmv_inr", "aov_gmv_inr", "refund_rate_pct", "night_share_pct", "on_time_pct", "cm_per_order_inr", "total_cm_inr"]], use_container_width=True, hide_index=True)
    _download_btn(city_all, "zippto_city_metrics_filtered.csv", "Download City Scorecard CSV")


# =============================================================================
# PAGE 5: CUSTOMER ANALYTICS
# =============================================================================
elif page == "Customer Analytics":
    ui.render_header("Customer Behavior, Repeat Rate & Retention", "Understanding night customer stickiness and daytime ordering patterns")
    scope = post_df if len(post_df) > 0 else df
    night_s = scope.loc[scope["is_night_order"]]
    cust_n = night_s.groupby("customer_id", as_index=False).agg(night_orders=("order_id", "count"), night_gmv=("gmv", "sum"))

    n_cust = len(cust_n)
    n_rep = int((cust_n["night_orders"] >= 2).sum())
    rep_pct = 100.0 * n_rep / n_cust if n_cust > 0 else 0.0

    ui.render_kpi_row([
        ("Unique Night Customers", f"{n_cust:,}", "1+ night order in scope", "neutral"),
        ("Repeat Night Customers", f"{n_rep:,}", "2+ night orders", "positive"),
        ("Night Repeat Rate", f"{rep_pct:.2f}%", "Core habit metric", "positive" if rep_pct >= 50 else "neutral"),
        ("Avg Night Orders / User", f"{cust_n['night_orders'].mean():.2f}" if n_cust else "0", "Among night buyers", "neutral"),
    ])

    c1, c2 = st.columns(2)
    with c1:
        dist = cust_n["night_orders"].clip(upper=10).value_counts().sort_index().reset_index()
        dist.columns = ["orders_bucket", "customers"]
        dist["orders_bucket"] = dist["orders_bucket"].astype(str).replace("10", "10+")
        fig = px.bar(dist, x="orders_bucket", y="customers", title="Night Order Frequency Distribution (Per Customer)", color_discrete_sequence=[config.PALETTE["primary"]])
        fig.update_layout(plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", xaxis_title="Night Orders Placed", yaxis_title="Customers")
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        st.markdown('<div class="section-title">Bonus 1: Daytime Behavior (Observational)</div>', unsafe_allow_html=True)
        bd = data["bonus_daytime"][["segment", "customers", "avg_pre_launch_orders", "avg_post_day_orders", "post_vs_pre_day_change", "avg_day_aov"]]
        st.dataframe(bd, use_container_width=True, hide_index=True)
        st.caption("⚠️ Observational comparison only — does not establish causality (night buyers may be inherently higher-engagement users).")

    # Weekly cohort retention heatmap among night customers
    if len(night_s) > 0:
        first_wk = night_s.groupby("customer_id")["week_number"].min().rename("cohort_week")
        coh = night_s[["customer_id", "week_number"]].drop_duplicates().join(first_wk, on="customer_id")
        coh["age"] = coh["week_number"] - coh["cohort_week"]
        mat = coh.pivot_table(index="cohort_week", columns="age", values="customer_id", aggfunc="nunique")
        if not mat.empty and 0 in mat.columns:
            ret_pct = mat.div(mat[0], axis=0) * 100.0
            fig_coh = px.imshow(ret_pct.round(1), text_auto=True, color_continuous_scale="Blues", aspect="auto",
                                labels=dict(x="Weeks Since First Night Order", y="First Night Order Week", color="Retention (%)"),
                                title="Night Customer Weekly Retention Cohort (%)")
            fig_coh.update_layout(height=360, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
            st.plotly_chart(fig_coh, use_container_width=True)


# =============================================================================
# PAGE 6: EXPERIMENT ANALYSIS
# =============================================================================
elif page == "Experiment Analysis":
    ui.render_header("Free-Delivery Experiment & Novelty Analysis", "User-level randomized evaluation (n = 42,000 assigned users, Sept 28 – Nov 22, 2026)")
    es = data["exp_summary"]
    er = data["exp_results"]
    ew = data["exp_weekly"].sort_values("week_number")
    w_first, w_last = ew.iloc[0], ew.iloc[-1]
    r_ord = er.loc[er["metric"] == "Night orders per assigned user"].iloc[0]
    r_cm = er.loc[er["metric"] == "Night contribution margin per assigned user (INR)"].iloc[0]
    r_aov = er.loc[er["metric"].str.startswith("Night AOV")].iloc[0]
    r_day = er.loc[er["metric"] == "Day orders per assigned user"].iloc[0]

    ui.render_kpi_row([
        ("Free-Delivery Night Rate", f"{es['fd_night_orders_per_user']:.4f}", f"{es['fd_night_orders']:,} / {es['n_free_delivery']:,} users", "neutral"),
        ("Control Night Rate", f"{es['ctrl_night_orders_per_user']:.4f}", f"{es['ctrl_night_orders']:,} / {es['n_control']:,} users", "neutral"),
        ("Relative Order Lift", f"{es['night_orders_lift_pct']:+.2f}%", f"p = {r_ord['p_value']:.2e} (8-wk avg)", "positive"),
        ("CM / Assigned User Diff", ui.fmt_inr(r_cm["abs_diff"], 2), f"FD: {ui.fmt_inr(r_cm['free_delivery'], 2)} vs Ctrl: {ui.fmt_inr(r_cm['control'], 2)}", "negative" if r_cm["abs_diff"] < 0 else "positive"),
    ])

    st.markdown(
        f'<div class="callout-box callout-neg"><strong>Novelty Effect Confirmed (p = {es["novelty_lift_slope_p_value"]:.4f}):</strong> '
        f'Free-delivery lift started at <strong>{w_first["orders_per_user_lift_pct"]:+.1f}% in Week {int(w_first["week_number"])}</strong> '
        f'but decayed at <strong>{es["novelty_lift_slope_pp_per_week"]:+.2f} pp/week</strong>, '
        f'reaching <strong>{w_last["orders_per_user_lift_pct"]:+.2f}% in Week {int(w_last["week_number"])}</strong>. '
        f'Waiving the {ui.fmt_inr(es["delivery_fee_subsidy_per_order_inr"])} delivery fee cost '
        f'<strong>{ui.fmt_inr(es["total_delivery_fee_subsidy_inr"])}</strong> in direct subsidy with no statistically significant '
        f'AOV lift (p = {r_aov["p_value"]:.3f}) or daytime spillover (p = {r_day["p_value"]:.3f}).</div>',
        unsafe_allow_html=True,
    )

    fig_rate, fig_lift = charts.chart_experiment_novelty(ew)
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(fig_rate, use_container_width=True)
    with c2:
        st.plotly_chart(fig_lift, use_container_width=True)

    # City x Fee Policy margin comparison (crucial strategic chart)
    ec = data["exp_city"].sort_values("ctrl_night_cm_per_order_inr", ascending=False)
    fig_city_fee = go.Figure()
    fig_city_fee.add_trace(go.Bar(x=ec["city"], y=ec["ctrl_night_cm_per_order_inr"], name="Control (₹25 Fee)", marker_color=config.PALETTE["positive"]))
    fig_city_fee.add_trace(go.Bar(x=ec["city"], y=ec["fd_night_cm_per_order_inr"], name="Free Delivery (₹0 Fee)", marker_color=config.PALETTE["negative"]))
    fig_city_fee.add_hline(y=0, line_color="#0F172A", line_width=1.2)
    fig_city_fee.update_layout(
        barmode="group", title="Night CM / Order by City & Fee Policy (₹)",
        yaxis_title="₹ / Night Order", plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", height=360,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    st.plotly_chart(fig_city_fee, use_container_width=True)

    st.markdown('<div class="section-title">User-Level Hypothesis Tests & 95% Confidence Intervals</div>', unsafe_allow_html=True)
    st.dataframe(data["exp_results"][["metric", "population", "free_delivery", "control", "abs_diff", "rel_lift_pct", "ci_95_low", "ci_95_high", "p_value", "stat_significant"]], use_container_width=True, hide_index=True)

    c3, c4 = st.columns(2)
    with c3:
        st.markdown('<div class="section-title">Randomization Balance Check</div>', unsafe_allow_html=True)
        st.dataframe(data["exp_balance"], use_container_width=True, hide_index=True)
    with c4:
        st.markdown('<div class="section-title">Experiment Lift by City</div>', unsafe_allow_html=True)
        st.dataframe(data["exp_city"], use_container_width=True, hide_index=True)


# =============================================================================
# PAGE 7: FORECAST & ASK THE DATA (BONUS 2 & 3)
# =============================================================================
elif page == "Forecast & Ask the Data":
    ui.render_header("4-Week Night Demand Forecast & Ask the Data", "Bonus Analytics: Time-series forecasting (Weeks 17–20) + safe natural-language query layer")

    fs = data["fc_summary"]
    ui.render_kpi_row([
        ("Selected Model", fs["best_model"], f"Holdout MAE: {fs['best_mae']:.1f} orders", "neutral"),
        ("4-Wk Forecast Total", f"{fs['total_forecast_4wk_orders']:,.0f}", "Weeks 17–20 (28 days)", "neutral"),
        ("Last 4-Wk Actual Total", f"{fs['total_actual_last_28d']:,.0f}", "Weeks 13–16", "neutral"),
        ("Implied Change", f"{fs['implied_4wk_growth_pct']:+.2f}%", f"Holdout MAPE: {fs['best_mape_pct']:.2f}%", "neutral"),
    ])
    st.plotly_chart(charts.chart_forecast(data["fc_hist"], data["fc_future"]), use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="section-title">Model Comparison (14-Day Holdout)</div>', unsafe_allow_html=True)
        st.dataframe(data["fc_models"], use_container_width=True, hide_index=True)
    with c2:
        st.markdown('<div class="section-title">Weekly Forecast Summary (Weeks 17–20)</div>', unsafe_allow_html=True)
        st.dataframe(data["fc_weekly"], use_container_width=True, hide_index=True)

    st.markdown('<div class="section-title">Ask the Data (Controlled Analytical Layer)</div>', unsafe_allow_html=True)
    st.caption("Queries run strictly against pre-validated Python functions on the filtered dataset — never arbitrary SQL.")
    preset = st.selectbox(
        "Quick example questions:",
        [
            "Custom question...",
            "Which city has the worst night margin?",
            "What is the night repeat rate?",
            "Are free-delivery customers ordering more?",
            "Which hour has the highest order volume?",
            "How does night AOV compare with day AOV?",
            "What is the night vs day refund rate?",
            "Are night orders making or losing money?",
        ],
    )
    user_q = st.text_input("Ask a question:", value="" if preset == "Custom question..." else preset)
    if user_q:
        ans = ui.answer_natural_language_question(user_q, df, sn_filt, data["exp_users"], data["dq_report"])
        st.markdown(f"**{ans['title']}**")
        st.markdown(ans["answer"])
        if ans["table"] is not None:
            st.dataframe(ans["table"], use_container_width=True, hide_index=True)


# =============================================================================
# PAGE 8: DATA QUALITY & AUDIT
# =============================================================================
elif page == "Data Quality & Audit":
    ui.render_header("Data Quality & Pipeline Reconciliation Audit", "Complete lineage from 340,249 raw rows to 316,981 validated delivered orders")
    cs = data["cleaning_summary"]
    vs = data["validation_summary"]

    ui.render_kpi_row([
        ("Raw Rows Ingested", f"{cs['raw_rows']:,}", "16 weeks raw orders.csv", "neutral"),
        ("Duplicates Removed", f"{cs['duplicate_order_id_rows_removed']:,}", f"{cs['raw_exact_duplicate_rows']:,} exact + {cs['duplicate_order_id_rows_removed']-cs['raw_exact_duplicate_rows']:,} cross-src", "neutral"),
        ("UTC Rows Converted", f"{cs['raw_utc_rows']:,}", "legacy_pos → Asia/Kolkata", "neutral"),
        ("Automated Checks Passed", f"{vs['passed_checks']}/{vs['total_checks']}", "100% reconciled", "positive"),
    ])

    st.markdown('<div class="section-title">Data Quality Issues Resolved (Before vs After)</div>', unsafe_allow_html=True)
    st.dataframe(data["dq_report"], use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="section-title">City Spelling Normalization (13 → 4)</div>', unsafe_allow_html=True)
        st.dataframe(data["city_audit"], use_container_width=True, hide_index=True)
    with c2:
        st.markdown('<div class="section-title">Automated Validation Results</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(vs["checks"]), use_container_width=True, hide_index=True)

    _download_btn(data["dq_report"], "zippto_data_quality_report.csv", "Download Data Quality Audit CSV")
