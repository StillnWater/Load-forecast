"""Diagnostics helpers for understanding forecast error by time segment."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def grouped_forecast_metrics(actual: pd.Series, predicted, group_by: str = "hour") -> dict:
    """Summarize held-out errors by hour of day or weekday.

    Zero actual values remain in MAE/RMSE and are excluded from MAPE only.
    """
    if group_by not in {"hour", "weekday"}:
        raise ValueError("group_by must be either 'hour' or 'weekday'")
    if not isinstance(actual.index, pd.DatetimeIndex):
        raise ValueError("actual values must use a DatetimeIndex")

    predictions = pd.Series(list(predicted), index=actual.index, dtype="float64")
    frame = pd.DataFrame({
        "actual": pd.to_numeric(actual, errors="coerce"),
        "predicted": predictions,
    })
    if frame.isna().any().any():
        raise ValueError("Actual and predicted values must all be finite numbers")
    if frame.empty:
        raise ValueError("No valid actual and predicted values were provided")

    if group_by == "hour":
        frame["group_key"] = frame.index.hour
        group_keys = range(24)
        label_for = lambda key: f"{key:02d}:00"
    else:
        frame["group_key"] = frame.index.dayofweek
        group_keys = range(7)
        label_for = lambda key: WEEKDAYS[key]

    metrics = []
    for key in group_keys:
        group = frame.loc[frame["group_key"] == key]
        if group.empty:
            continue
        errors = group["actual"] - group["predicted"]
        absolute_errors = errors.abs()
        denominator = group["actual"].abs().replace(0, np.nan)
        mape = (absolute_errors / denominator).mean() * 100
        metrics.append({
            "label": label_for(key),
            "samples": int(len(group)),
            "mae": float(absolute_errors.mean()),
            "rmse": float(math.sqrt((errors ** 2).mean())),
            "mape": None if pd.isna(mape) else float(mape),
        })

    return {"group_by": group_by, "metrics": metrics}
