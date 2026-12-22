"""Reusable Plotly chart builders for the Zippto Night Owl dashboard."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src import config


def _apply_layout(fig: go.Figure, title: str = "", height: int = 380, y_title: str = "", x_title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#142B4A", family="Inter, Arial, sans-serif")),
        height=height,
        margin=dict(l=40, r=20, t=50, b=40),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(color="#1E293B", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        xaxis=dict(title=x_title, gridcolor="#F1F5F9", linecolor="#CBD5E1"),
        yaxis=dict(title=y_title, gridcolor="#E2E8F0", zerolinecolor="#94A3B8"),
    )
    return fig


def chart_weekly_orders(weekly: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for label, color in [("Day", config.PALETTE["primary"]), ("Night", config.PALETTE["accent"])]:
        sub = weekly.loc[weekly["day_or_night"] == label].sort_values("week_number")
        fig.add_trace(
            go.Scatter(
                x=sub["week_number"], y=sub["orders"],
                name=label, mode="lines+markers",
                line=dict(color=color, width=2.5),
                marker=dict(size=7),
                hovertemplate="Week %{x}<br>Orders: %{y:,}<extra>" + label + "</extra>",
            )
        )
    fig.add_vline(x=8.5, line_dash="dash", line_color="#64748B", annotation_text="Night Launch (Wk 9)", annotation_position="top left")
    return _apply_layout(fig, "Weekly Delivered Orders (All 16 Weeks)", y_title="Delivered Orders", x_title="Week Number")


def chart_weekly_cm(weekly: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for label, color in [("Day", config.PALETTE["positive"]), ("Night", config.PALETTE["negative"])]:
        sub = weekly.loc[weekly["day_or_night"] == label].sort_values("week_number")
        fig.add_trace(
            go.Bar(
                x=sub["week_number"], y=sub["cm_per_order_inr"],
                name=label, marker_color=color,
                hovertemplate="Week %{x}<br>CM/Order: ₹%{y:,.2f}<extra>" + label + "</extra>",
            )
        )
    fig.add_hline(y=0, line_color="#0F172A", line_width=1.2)
    fig.add_vline(x=8.5, line_dash="dash", line_color="#64748B", annotation_text="Launch", annotation_position="top left")
    fig.update_layout(barmode="group")
    return _apply_layout(fig, "Contribution Margin per Order by Week (₹)", y_title="₹ / Order", x_title="Week Number")


def chart_hourly_volume_and_margin(hourly: pd.DataFrame) -> tuple[go.Figure, go.Figure]:
    df = hourly.sort_values("order_hour")
    colors = ["#F59E0B" if h in (0, 1, 2, 3) else "#2463A6" for h in df["order_hour"]]
    fig_vol = go.Figure(go.Bar(
        x=df["order_hour"], y=df["orders"],
        marker_color=colors,
        hovertemplate="Hour %{x:02d}:00 IST<br>Orders: %{y:,}<extra></extra>",
    ))
    fig_vol.add_vrect(x0=-0.5, x1=3.5, fillcolor="#FEF3C7", opacity=0.35, line_width=0, annotation_text="Night Window", annotation_position="top left")
    _apply_layout(fig_vol, "Orders by Hour of Day (IST)", y_title="Delivered Orders", x_title="Hour (IST)")
    fig_vol.update_xaxes(tickmode="linear", dtick=1)

    cm_colors = ["#16A34A" if v >= 0 else "#DC2626" for v in df["cm_per_order_inr"]]
    fig_cm = go.Figure(go.Bar(
        x=df["order_hour"], y=df["cm_per_order_inr"],
        marker_color=cm_colors,
        hovertemplate="Hour %{x:02d}:00 IST<br>CM/Order: ₹%{y:,.2f}<extra></extra>",
    ))
    fig_cm.add_vrect(x0=-0.5, x1=3.5, fillcolor="#FEE2E2", opacity=0.3, line_width=0, annotation_text="Night Window", annotation_position="top left")
    fig_cm.add_hline(y=0, line_color="#0F172A", line_width=1.2)
    _apply_layout(fig_cm, "Contribution Margin per Order by Hour (IST)", y_title="₹ / Order", x_title="Hour (IST)")
    fig_cm.update_xaxes(tickmode="linear", dtick=1)
    return fig_vol, fig_cm


def chart_waterfall(wf_df: pd.DataFrame, period: str = "Night") -> go.Figure:
    sub = wf_df.loc[wf_df["period"] == period].copy()
    measures = sub["kind"].tolist()
    vals = sub["per_order_inr"].tolist()
    text = [f"₹{v:+,.1f}" if m == "relative" else f"₹{v:,.1f}" for v, m in zip(vals, measures)]
    fig = go.Figure(go.Waterfall(
        orientation="v",
        measure=measures,
        x=sub["step"],
        y=vals,
        text=text,
        textposition="outside",
        connector=dict(line=dict(color="#94A3B8", width=1)),
        increasing=dict(marker=dict(color=config.PALETTE["positive"])),
        decreasing=dict(marker=dict(color=config.PALETTE["negative"])),
        totals=dict(marker=dict(color=config.PALETTE["primary"])),
    ))
    fig.add_hline(y=0, line_color="#0F172A", line_width=1)
    return _apply_layout(fig, f"{period} Order Economics Waterfall (₹ / Order)", height=420, y_title="₹ / Order")


def chart_city_comparison(city_df: pd.DataFrame, y_col: str, title: str, y_title: str, color_by_sign: bool = False) -> go.Figure:
    df = city_df.sort_values(y_col, ascending=False)
    if color_by_sign:
        colors = [config.PALETTE["positive"] if v >= 0 else config.PALETTE["negative"] for v in df[y_col]]
    else:
        colors = config.PALETTE["primary"]
    fig = go.Figure(go.Bar(
        x=df["city"], y=df[y_col],
        marker_color=colors,
        text=[f"{v:,.1f}" for v in df[y_col]],
        textposition="outside",
    ))
    if color_by_sign:
        fig.add_hline(y=0, line_color="#0F172A", line_width=1.2)
    return _apply_layout(fig, title, y_title=y_title)


def chart_city_hour_heatmap(chb: pd.DataFrame) -> go.Figure:
    piv = chb.pivot(index="city", columns="hour_band", values="cm_per_order_inr")
    cols_order = [b for b in config.HOUR_BAND_ORDER if b in piv.columns]
    piv = piv[cols_order]
    fig = px.imshow(
        piv,
        text_auto=".1f",
        aspect="auto",
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0,
        labels=dict(color="CM / Order (₹)"),
    )
    return _apply_layout(fig, "Contribution Margin / Order (₹): City × Hour Band", height=360)


def chart_experiment_novelty(exp_weekly: pd.DataFrame) -> tuple[go.Figure, go.Figure]:
    fig_rate = go.Figure()
    fig_rate.add_trace(go.Scatter(
        x=exp_weekly["week_number"], y=exp_weekly["fd_orders_per_user"],
        name="Free Delivery", mode="lines+markers", line=dict(color=config.PALETTE["primary"], width=2.5),
    ))
    fig_rate.add_trace(go.Scatter(
        x=exp_weekly["week_number"], y=exp_weekly["ctrl_orders_per_user"],
        name="Control (₹25 fee)", mode="lines+markers", line=dict(color=config.PALETTE["neutral"], width=2.5, dash="dash"),
    ))
    _apply_layout(fig_rate, "Weekly Night Orders per Assigned User", y_title="Orders / Assigned User", x_title="Week Number")

    fig_lift = go.Figure(go.Bar(
        x=exp_weekly["week_number"], y=exp_weekly["orders_per_user_lift_pct"],
        marker_color=config.PALETTE["positive"],
        text=[f"{v:+.1f}%" for v in exp_weekly["orders_per_user_lift_pct"]],
        textposition="outside",
    ))
    fig_lift.add_hline(y=0, line_color="#0F172A", line_width=1)
    _apply_layout(fig_lift, "Weekly Relative Lift (%) — Novelty Check", y_title="Lift (%)", x_title="Week Number")
    return fig_rate, fig_lift


def chart_forecast(hist: pd.DataFrame, fc: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=hist["date"], y=hist["actual_night_orders"],
        name="Actual Night Orders", mode="lines+markers",
        line=dict(color=config.PALETTE["primary"], width=2),
        marker=dict(size=4),
    ))
    fig.add_trace(go.Scatter(
        x=list(fc["date"]) + list(fc["date"])[::-1],
        y=list(fc["upper_95"]) + list(fc["lower_95"])[::-1],
        fill="toself", fillcolor="rgba(245, 158, 11, 0.2)",
        line=dict(color="rgba(255,255,255,0)"),
        name="95% Prediction Interval", hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=fc["date"], y=fc["forecast_night_orders"],
        name=f"Forecast ({fc['model'].iloc[0]})", mode="lines",
        line=dict(color=config.PALETTE["accent"], width=2.5, dash="dash"),
    ))
    return _apply_layout(fig, "Daily Night Demand: Actuals vs 4-Week Forecast", height=390, y_title="Night Delivered Orders", x_title="Date (IST)")

