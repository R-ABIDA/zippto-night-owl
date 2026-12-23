"""Reusable UI components, theme CSS, and safe Ask-the-Data layer for Streamlit."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import config


CUSTOM_CSS = """
<style>
/* App canvas */
.stApp {
    background-color: #F4F7FB;
    color: #0F172A;
}
/* Sidebar enterprise navy */
[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div,
[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] > div {
    background-color: #1E3A5F !important;
    border-color: #335580 !important;
    color: #FFFFFF !important;
}

/* Sidebar date input — black date numbers */
[data-testid="stSidebar"] .stDateInput input {
    background-color: #FFFFFF !important;
    border: 1px solid #8FB4DD !important;
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
    opacity: 1 !important;
}
[data-testid="stSidebar"] .stDateInput input:focus {
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
}
/* Main area inputs & dropdowns — crisp white surface with dark slate text */
[data-testid="stMain"] .stSelectbox div[data-baseweb="select"] > div,
[data-testid="stMain"] .stTextInput input,
[data-testid="stMain"] .stMultiSelect div[data-baseweb="select"] > div,
[data-testid="stMain"] .stDateInput input {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
}
[data-testid="stMain"] .stSelectbox div[data-baseweb="select"] span,
[data-testid="stMain"] .stSelectbox div[data-baseweb="select"] div,
[data-testid="stMain"] .stSelectbox svg {
    color: #0F172A !important;
    fill: #0F172A !important;
}
[data-testid="stMain"] .stTextInput input::placeholder {
    color: #64748B !important;
    opacity: 1 !important;
}
[data-testid="stMain"] .stTextInput input:focus,
[data-testid="stMain"] .stSelectbox div[data-baseweb="select"] > div:focus-within {
    border-color: #2463A6 !important;
    box-shadow: 0 0 0 2px rgba(36, 99, 166, 0.18) !important;
}
div[data-baseweb="popover"] ul,
div[data-baseweb="popover"] li {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
}
div[data-baseweb="popover"] li:hover {
    background-color: #EBF2FA !important;
    color: #142B4A !important;
}
/* Main area download buttons */
[data-testid="stMain"] .stDownloadButton button {
    background-color: #2463A6 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 8px !important;
}
[data-testid="stMain"] .stDownloadButton button:hover {
    background-color: #142B4A !important;
    color: #FFFFFF !important;
}
/* Main header banner */
.hero-banner {
    background: linear-gradient(135deg, #142B4A 0%, #2463A6 100%);
    padding: 1.25rem 1.75rem;
    border-radius: 12px;
    color: #FFFFFF;
    margin-bottom: 1.25rem;
    box-shadow: 0 2px 8px rgba(20, 43, 74, 0.12);
}
.hero-banner h1 {
    margin: 0;
    font-size: 1.6rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: #FFFFFF;
}
.hero-banner p {
    margin: 0.25rem 0 0 0;
    font-size: 0.92rem;
    color: #DBEAFE;
}
/* KPI cards */
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 0.95rem 1.1rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    height: 100%;
}
.kpi-label {
    font-size: 0.76rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #64748B;
    margin-bottom: 0.35rem;
}
.kpi-value {
    font-size: 1.48rem;
    font-weight: 700;
    color: #0F172A;
    line-height: 1.2;
}
.kpi-delta-pos {
    font-size: 0.78rem;
    font-weight: 600;
    color: #16A34A;
    margin-top: 0.3rem;
}
.kpi-delta-neg {
    font-size: 0.78rem;
    font-weight: 600;
    color: #DC2626;
    margin-top: 0.3rem;
}
.kpi-delta-neu {
    font-size: 0.78rem;
    font-weight: 500;
    color: #64748B;
    margin-top: 0.3rem;
}
.section-title {
    font-size: 1.12rem;
    font-weight: 700;
    color: #142B4A;
    margin-top: 0.5rem;
    margin-bottom: 0.65rem;
    padding-bottom: 0.3rem;
    border-bottom: 2px solid #E2E8F0;
}
.callout-box {
    background: #FFFFFF;
    border-left: 4px solid #2463A6;
    border-radius: 6px;
    padding: 0.85rem 1.1rem;
    margin: 0.5rem 0 1rem 0;
    font-size: 0.9rem;
    color: #1E293B;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.callout-neg {
    border-left-color: #DC2626;
}
.callout-pos {
    border-left-color: #16A34A;
}
</style>
"""


def inject_theme() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, delta: str = "", tone: str = "neutral") -> str:
    cls = {"positive": "kpi-delta-pos", "negative": "kpi-delta-neg"}.get(tone, "kpi-delta-neu")
    delta_html = f'<div class="{cls}">{delta}</div>' if delta else ""
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'{delta_html}'
        f'</div>'
    )


def render_kpi_row(items: list[tuple[str, str, str, str]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, delta, tone) in zip(cols, items):
        with col:
            st.markdown(kpi_card(label, value, delta, tone), unsafe_allow_html=True)


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    v = abs(val)
    if decimals == 0:
        return f"{sign}₹{v:,.0f}"
    return f"{sign}₹{v:,.{decimals}f}"


def fmt_inr_compact(val: float) -> str:
    sign = "-" if val < 0 else ""
    v = abs(val)
    if v >= 1e7:
        return f"{sign}₹{v/1e7:.2f} Cr"
    if v >= 1e5:
        return f"{sign}₹{v/1e5:.2f} L"
    return f"{sign}₹{v:,.0f}"


def answer_natural_language_question(
    query: str,
    orders: pd.DataFrame,
    store_nights: pd.DataFrame,
    exp_users: pd.DataFrame,
    dq: pd.DataFrame,
) -> dict:
    """Controlled, deterministic natural-language analytics assistant (no arbitrary SQL).

    Answers common business questions directly from the filtered/analytical datasets.
    """
    q = query.strip().lower()
    post = orders.loc[orders["is_since_launch"]]
    night = post.loc[post["is_night_order"]]
    day = post.loc[~post["is_night_order"]]

    if any(k in q for k in ["worst", "most negative", "lose most", "city"]) and "margin" in q:
        if len(night) == 0:
            return {"title": "Worst Night City", "answer": "No night orders match the current filters.", "table": None}
        c = night.groupby("city", as_index=False).agg(
            night_orders=("order_id", "count"),
            net_revenue=("net_revenue_inr", "sum"),
            total_cm=("contribution_margin_inr", "sum"),
            cm_per_order=("contribution_margin_inr", "mean"),
        ).sort_values("cm_per_order")
        w = c.iloc[0]
        return {
            "title": "Worst-Performing Night City by Contribution Margin / Order",
            "answer": (
                f"**{w['city']}** has the most negative night contribution margin at "
                f"**{fmt_inr(w['cm_per_order'], 2)}/order** (total {fmt_inr(w['total_cm'], 0)} across {int(w['night_orders']):,} night orders)."
            ),
            "table": c,
        }

    if "repeat" in q:
        if len(night) == 0:
            return {"title": "Night Repeat Rate", "answer": "No night orders match the current filters.", "table": None}
        cn = night.groupby("customer_id").size()
        rep = int((cn >= 2).sum())
        tot = int(len(cn))
        rate = 100.0 * rep / tot
        return {
            "title": "Night Customer Repeat Rate",
            "answer": f"Of **{tot:,}** customers who placed a night order, **{rep:,}** placed 2+ night orders — a **{rate:.2f}%** repeat rate.",
            "table": cn.value_counts().sort_index().head(10).rename_axis("night_orders_per_customer").reset_index(name="customers"),
        }

    if any(k in q for k in ["free", "experiment", "control", "lift"]):
        fd_u = exp_users.loc[exp_users["experiment_group"] == "free_delivery"]
        ct_u = exp_users.loc[exp_users["experiment_group"] == "control"]
        r_fd = fd_u["night_orders"].mean()
        r_ct = ct_u["night_orders"].mean()
        lift = 100.0 * (r_fd - r_ct) / r_ct
        cm_fd = fd_u["night_cm_inr"].mean()
        cm_ct = ct_u["night_cm_inr"].mean()
        tbl = pd.DataFrame([
            {"group": "free_delivery", "assigned_users": len(fd_u), "night_orders_per_user": round(r_fd, 4), "night_cm_per_user_inr": round(cm_fd, 2)},
            {"group": "control", "assigned_users": len(ct_u), "night_orders_per_user": round(r_ct, 4), "night_cm_per_user_inr": round(cm_ct, 2)},
        ])
        return {
            "title": "Free-Delivery Experiment Comparison",
            "answer": (
                f"Yes, free-delivery users placed **{r_fd:.4f}** night orders/user vs **{r_ct:.4f}** in control "
                f"(**{lift:+.2f}%** lift). However, night CM/user is **{fmt_inr(cm_fd, 2)}** vs **{fmt_inr(cm_ct, 2)}** in control."
            ),
            "table": tbl,
        }

    if any(k in q for k in ["peak", "highest", "busiest"]) and "hour" in q:
        h = post.groupby("order_hour", as_index=False).agg(orders=("order_id", "count"), cm_per_order=("contribution_margin_inr", "mean")).sort_values("orders", ascending=False)
        top = h.iloc[0]
        return {
            "title": "Peak Order Volume Hour (IST)",
            "answer": f"Hour **{int(top['order_hour']):02d}:00–{int(top['order_hour']):02d}:59 IST** has the highest volume with **{int(top['orders']):,}** delivered orders (CM/order: {fmt_inr(top['cm_per_order'], 2)}).",
            "table": h.head(8),
        }

    if "aov" in q or "average order value" in q or "basket" in q:
        na = night["gmv"].mean() if len(night) else 0.0
        da = day["gmv"].mean() if len(day) else 0.0
        return {
            "title": "Night vs Day Average Order Value (GMV)",
            "answer": f"Night AOV is **{fmt_inr(na, 2)}** vs Day AOV of **{fmt_inr(da, 2)}** (difference: **{fmt_inr(na - da, 2)}**).",
            "table": pd.DataFrame([
                {"period": "Night", "orders": len(night), "aov_gmv_inr": round(na, 2)},
                {"period": "Day", "orders": len(day), "aov_gmv_inr": round(da, 2)},
            ]),
        }

    if "refund" in q:
        nr = 100.0 * night["refund_amount_inr"].sum() / night["gmv"].sum() if len(night) else 0.0
        dr = 100.0 * day["refund_amount_inr"].sum() / day["gmv"].sum() if len(day) else 0.0
        return {
            "title": "Night vs Day Refund Rate (GMV Basis)",
            "answer": f"Night refund rate is **{nr:.2f}%** vs Day refund rate of **{dr:.2f}%** (diff: **{nr - dr:+.2f} pp**).",
            "table": pd.DataFrame([
                {"period": "Night", "refunds_inr": round(night["refund_amount_inr"].sum(), 2), "refund_rate_pct": round(nr, 2)},
                {"period": "Day", "refunds_inr": round(day["refund_amount_inr"].sum(), 2), "refund_rate_pct": round(dr, 2)},
            ]),
        }

    if any(k in q for k in ["duplicate", "utc", "quality", "clean", "test"]):
        return {
            "title": "Data Quality Audit Summary",
            "answer": "Here is the validated data quality audit summary from the raw-to-clean pipeline.",
            "table": dq[["issue", "rows_affected", "before", "after"]],
        }

    if any(k in q for k in ["profit", "losing", "making", "margin"]):
        ncm = night["contribution_margin_inr"].mean() if len(night) else 0.0
        ntot = night["contribution_margin_inr"].sum() if len(night) else 0.0
        dcm = day["contribution_margin_inr"].mean() if len(day) else 0.0
        dtot = day["contribution_margin_inr"].sum() if len(day) else 0.0
        return {
            "title": "Night vs Day Profitability",
            "answer": (
                f"Night orders **{'lose' if ncm < 0 else 'make'}** **{fmt_inr(ncm, 2)}/order** (total {fmt_inr(ntot, 0)}). "
                f"Day orders generate **{fmt_inr(dcm, 2)}/order** (total {fmt_inr(dtot, 0)})."
            ),
            "table": pd.DataFrame([
                {"period": "Night", "orders": len(night), "cm_per_order_inr": round(ncm, 2), "total_cm_inr": round(ntot, 2)},
                {"period": "Day", "orders": len(day), "cm_per_order_inr": round(dcm, 2), "total_cm_inr": round(dtot, 2)},
            ]),
        }

    return {
        "title": "Try one of these supported questions",
        "answer": (
            "I answer validated questions from the analytical dataset (no unrestricted SQL execution). "
            "Try asking about: *worst night city margin*, *night repeat rate*, *free-delivery experiment lift*, "
            "*peak hour volume*, *night vs day AOV*, *refund rate*, *profitability*, or *data quality*."
        ),
        "table": None,
    }

