"""Bonus 2: Four-week (28-day) night demand forecast with model comparison & prediction intervals."""
from __future__ import annotations

import json
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from src import config


def run_night_demand_forecast(horizon_days: int = 28, save_outputs: bool = True) -> dict:
    """Forecast daily night delivered orders for the 4 weeks following 2026-11-22.

    Compares three transparent models on a 14-day rolling holdout:
      1. Seasonal Naive (lag 7 days)
      2. Holt-Winters Exponential Smoothing (additive trend + 7-day seasonality)
      3. SARIMA(1,0,0)(1,0,0,7)
    Selects best model by holdout MAE and produces 95% prediction intervals.
    """
    orders = pd.read_parquet(config.DATA_PROCESSED_DIR / "analytical_orders.parquet")
    night = orders.loc[orders["is_since_launch"] & orders["is_night_order"]].copy()

    daily = (
        night.groupby("order_date_ist", as_index=False)
        .agg(night_orders=("order_id", "count"), night_gmv=("gmv", "sum"))
        .sort_values("order_date_ist")
        .reset_index(drop=True)
    )
    # Reindex to ensure continuous 56-day series
    full_idx = pd.date_range("2026-09-28", config.DATASET_END_DATE, freq="D")
    daily = daily.set_index("order_date_ist").reindex(full_idx, fill_value=0).rename_axis("date").reset_index()

    y = daily["night_orders"].astype(float).to_numpy()
    holdout = 14
    train, test = y[:-holdout], y[-holdout:]

    # Model 1: Seasonal Naive (repeat last 7 days)
    snaive_pred = np.tile(train[-7:], int(np.ceil(holdout / 7)))[:holdout]
    snaive_mae = float(mean_absolute_error(test, snaive_pred))
    snaive_mape = float(mean_absolute_percentage_error(test, snaive_pred) * 100.0)

    # Model 2: Holt-Winters Exponential Smoothing (additive, seasonal_periods=7)
    hw_fit = ExponentialSmoothing(train, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated").fit(optimized=True)
    hw_pred = hw_fit.forecast(holdout)
    hw_mae = float(mean_absolute_error(test, hw_pred))
    hw_mape = float(mean_absolute_percentage_error(test, hw_pred) * 100.0)

    # Model 3: SARIMA(1,0,0)(1,0,0,7) with constant
    sar_fit = SARIMAX(train, order=(1, 0, 0), seasonal_order=(1, 0, 0, 7), trend="c", enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
    sar_pred = sar_fit.forecast(holdout)
    sar_mae = float(mean_absolute_error(test, sar_pred))
    sar_mape = float(mean_absolute_percentage_error(test, sar_pred) * 100.0)

    # Also simple flat 7-day moving average baseline
    ma7_pred = np.full(holdout, train[-7:].mean())
    ma7_mae = float(mean_absolute_error(test, ma7_pred))
    ma7_mape = float(mean_absolute_percentage_error(test, ma7_pred) * 100.0)

    model_comp = pd.DataFrame([
        {"model": "7-Day Moving Average", "holdout_mae": ma7_mae, "holdout_mape_pct": ma7_mape},
        {"model": "Seasonal Naive (lag-7)", "holdout_mae": snaive_mae, "holdout_mape_pct": snaive_mape},
        {"model": "Holt-Winters (Add, s=7)", "holdout_mae": hw_mae, "holdout_mape_pct": hw_mape},
        {"model": "SARIMA(1,0,0)(1,0,0,7)", "holdout_mae": sar_mae, "holdout_mape_pct": sar_mape},
    ]).sort_values("holdout_mae").reset_index(drop=True)

    best_model = str(model_comp.iloc[0]["model"])

    # Fit selected model (or best parametric model with native PIs) on full 56-day series
    future_dates = pd.date_range(pd.Timestamp(config.DATASET_END_DATE) + pd.Timedelta(days=1), periods=horizon_days, freq="D")

    if best_model == "Holt-Winters (Add, s=7)":
        full_hw = ExponentialSmoothing(y, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated").fit(optimized=True)
        fc_mean = full_hw.forecast(horizon_days)
        resid_std = float(np.std(full_hw.resid, ddof=1))
        # Growing horizon uncertainty approximation
        steps = np.arange(1, horizon_days + 1)
        ci_half = 1.96 * resid_std * np.sqrt(1.0 + 0.02 * (steps - 1))
        fc_low, fc_high = np.maximum(0, fc_mean - ci_half), fc_mean + ci_half
    elif best_model == "SARIMA(1,0,0)(1,0,0,7)":
        full_sar = SARIMAX(y, order=(1, 0, 0), seasonal_order=(1, 0, 0, 7), trend="c", enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
        sf = full_sar.get_forecast(steps=horizon_days)
        fc_mean = np.maximum(0, np.asarray(sf.predicted_mean))
        ci = np.asarray(sf.conf_int(alpha=0.05))
        fc_low, fc_high = np.maximum(0, ci[:, 0]), ci[:, 1]
    elif best_model == "Seasonal Naive (lag-7)":
        fc_mean = np.tile(y[-7:], int(np.ceil(horizon_days / 7)))[:horizon_days]
        resid_std = float(np.std(test - snaive_pred, ddof=1))
        fc_low, fc_high = np.maximum(0, fc_mean - 1.96 * resid_std), fc_mean + 1.96 * resid_std
    else:
        fc_mean = np.full(horizon_days, y[-7:].mean())
        resid_std = float(np.std(test - ma7_pred, ddof=1))
        fc_low, fc_high = np.maximum(0, fc_mean - 1.96 * resid_std), fc_mean + 1.96 * resid_std

    fc_df = pd.DataFrame({
        "date": future_dates,
        "forecast_night_orders": np.round(fc_mean, 1),
        "lower_95": np.round(fc_low, 1),
        "upper_95": np.round(fc_high, 1),
        "type": "Forecast",
        "model": best_model,
    })

    hist_df = pd.DataFrame({
        "date": daily["date"],
        "actual_night_orders": daily["night_orders"].astype(float),
        "day_of_week": daily["date"].dt.day_name(),
        "type": "Actual",
    })

    # Weekly aggregated forecast (Weeks 17-20)
    fc_df["forecast_week"] = (np.arange(horizon_days) // 7) + 17
    weekly_fc = fc_df.groupby("forecast_week", as_index=False).agg(
        week_start=("date", "min"),
        forecast_orders=("forecast_night_orders", "sum"),
        lower_95=("lower_95", "sum"),
        upper_95=("upper_95", "sum"),
    )

    summary = {
        "best_model": best_model,
        "holdout_days": holdout,
        "training_days_full": int(len(daily)),
        "forecast_horizon_days": horizon_days,
        "total_forecast_4wk_orders": float(fc_df["forecast_night_orders"].sum()),
        "avg_daily_actual_last_14d": float(test.mean()),
        "avg_daily_forecast_28d": float(fc_df["forecast_night_orders"].mean()),
        "total_actual_last_28d": float(y[-28:].sum()),
        "implied_4wk_growth_pct": float(100.0 * (fc_df["forecast_night_orders"].sum() - y[-28:].sum()) / y[-28:].sum()),
        "best_mae": float(model_comp.iloc[0]["holdout_mae"]),
        "best_mape_pct": float(model_comp.iloc[0]["holdout_mape_pct"]),
    }

    if save_outputs:
        hist_df.to_csv(config.DATA_PROCESSED_DIR / "forecast_history_daily.csv", index=False)
        fc_df.to_csv(config.DATA_PROCESSED_DIR / "forecast_future_daily.csv", index=False)
        weekly_fc.to_csv(config.DATA_PROCESSED_DIR / "forecast_future_weekly.csv", index=False)
        model_comp.to_csv(config.DATA_PROCESSED_DIR / "forecast_model_comparison.csv", index=False)
        (config.DATA_PROCESSED_DIR / "forecast_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return {
        "history": hist_df,
        "forecast": fc_df,
        "weekly_forecast": weekly_fc,
        "model_comparison": model_comp,
        "summary": summary,
    }


if __name__ == "__main__":
    res = run_night_demand_forecast(save_outputs=True)
    print("=== FORECAST MODEL COMPARISON (14-DAY HOLDOUT) ===")
    print(res["model_comparison"].to_string(index=False))
    print("\n=== WEEKLY 4-WEEK FORECAST (WEEKS 17-20) ===")
    print(res["weekly_forecast"].to_string(index=False))
    print("\n=== FORECAST SUMMARY ===")
    print(json.dumps(res["summary"], indent=2))

