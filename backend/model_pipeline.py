"""
model_pipeline.py
------------------
Reusable data + model pipeline for the Short-Term Load Forecasting API.
Same logic as the standalone load_forecasting.py script, refactored so the
Flask app can import and reuse it (train once, cache, serve predictions).
"""

import os
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
import joblib

FEATURE_COLUMNS = [
    "hour", "dayofweek", "month", "quarter", "dayofyear", "weekofyear", "is_weekend",
    "hour_sin", "hour_cos", "month_sin", "month_cos", "dow_sin", "dow_cos",
    "lag_1h", "lag_24h", "lag_168h",
    "rolling_mean_24h", "rolling_std_24h",
]
TARGET_COLUMN = "load"


# ----------------------------------------------------------------------
# LOAD & CLEAN
# ----------------------------------------------------------------------
def load_data(csv_path: str, datetime_col: str = "Datetime", target_col: str = "PJME_MW") -> pd.DataFrame:
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV file not found at: {csv_path}")

    df = pd.read_csv(csv_path)
    df[datetime_col] = pd.to_datetime(df[datetime_col])
    df = df.rename(columns={datetime_col: "datetime", target_col: "load"})
    df = df[["datetime", "load"]]
    df = df.drop_duplicates(subset="datetime")
    df = df.sort_values("datetime").set_index("datetime")

    full_range = pd.date_range(start=df.index.min(), end=df.index.max(), freq="h")
    df = df.reindex(full_range)
    df.index.name = "datetime"

    df["load"] = df["load"].interpolate(method="time")
    df = df.dropna(subset=["load"])
    df = df[df["load"] > 0]
    return df


# ----------------------------------------------------------------------
# FEATURE ENGINEERING
# ----------------------------------------------------------------------
def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    idx = df.index
    df["hour"] = idx.hour
    df["dayofweek"] = idx.dayofweek
    df["month"] = idx.month
    df["quarter"] = idx.quarter
    df["dayofyear"] = idx.dayofyear
    df["weekofyear"] = idx.isocalendar().week.astype(int)
    df["is_weekend"] = (df["dayofweek"] >= 5).astype(int)
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["dow_sin"] = np.sin(2 * np.pi * df["dayofweek"] / 7)
    df["dow_cos"] = np.cos(2 * np.pi * df["dayofweek"] / 7)
    return df


def add_lag_and_rolling_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["lag_1h"] = df["load"].shift(1)
    df["lag_24h"] = df["load"].shift(24)
    df["lag_168h"] = df["load"].shift(168)
    df["rolling_mean_24h"] = df["load"].shift(1).rolling(window=24).mean()
    df["rolling_std_24h"] = df["load"].shift(1).rolling(window=24).std()
    return df


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = add_time_features(df)
    df = add_lag_and_rolling_features(df)
    df = df.dropna()
    return df


def time_based_split(df: pd.DataFrame, test_fraction: float = 0.15):
    split_idx = int(len(df) * (1 - test_fraction))
    return df.iloc[:split_idx], df.iloc[split_idx:]


def train_model(X_train, y_train, n_estimators=200, max_depth=18) -> RandomForestRegressor:
    model = RandomForestRegressor(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=42,
    )
    model.fit(X_train, y_train)
    return model


def evaluate(y_true, y_pred) -> dict:
    mae = mean_absolute_error(y_true, y_pred)
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mape = float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100)
    return {"mae": float(mae), "rmse": rmse, "mape": mape}


def feature_importance(model, feature_names) -> list:
    importances = pd.Series(model.feature_importances_, index=feature_names)
    importances = importances.sort_values(ascending=False)
    return [{"feature": k, "importance": float(v)} for k, v in importances.items()]


# ----------------------------------------------------------------------
# TRAIN-OR-LOAD (with disk cache so the API doesn't retrain every restart)
# ----------------------------------------------------------------------
def train_or_load(csv_path: str, cache_path: str, datetime_col="Datetime", target_col="PJME_MW"):
    """
    Returns (model, df_clean, df_featured, metrics, feature_importances).
    df_clean is the cleaned raw series (for the /history endpoint, which needs
    the full resolution actuals, not just the post-lag-warmup rows).
    """
    df_clean = load_data(csv_path, datetime_col, target_col)
    df_featured = build_features(df_clean)
    train, test = time_based_split(df_featured)

    X_train, y_train = train[FEATURE_COLUMNS], train[TARGET_COLUMN]
    X_test, y_test = test[FEATURE_COLUMNS], test[TARGET_COLUMN]

    if os.path.exists(cache_path):
        cached = joblib.load(cache_path)
        model = cached["model"]
        metrics = cached["metrics"]
    else:
        model = train_model(X_train, y_train)
        y_pred = model.predict(X_test)
        metrics = evaluate(y_test.values, y_pred)
        joblib.dump({"model": model, "metrics": metrics}, cache_path)

    fi = feature_importance(model, FEATURE_COLUMNS)
    return model, df_clean, df_featured, metrics, fi


# ----------------------------------------------------------------------
# RECURSIVE MULTI-STEP FORECAST
# ----------------------------------------------------------------------
def forecast_future(model, df_featured: pd.DataFrame, horizon: int = 24) -> pd.DataFrame:
    """
    Predicts `horizon` hours beyond the last known timestamp in df_featured,
    feeding each prediction back in as the lag_1h / rolling stats for the next step.
    lag_24h and lag_168h fall back to actual history where available.
    """
    history = df_featured["load"].copy()  # datetime-indexed actual series (post feature-build)
    last_ts = history.index[-1]
    future_index = pd.date_range(start=last_ts + pd.Timedelta(hours=1), periods=horizon, freq="h")

    extended = history.copy()  # will grow with predicted values as we go
    predictions = []

    for ts in future_index:
        row = {}
        row["hour"] = ts.hour
        row["dayofweek"] = ts.dayofweek
        row["month"] = ts.month
        row["quarter"] = ts.quarter
        row["dayofyear"] = ts.dayofyear
        row["weekofyear"] = int(ts.isocalendar().week)
        row["is_weekend"] = int(ts.dayofweek >= 5)
        row["hour_sin"] = np.sin(2 * np.pi * ts.hour / 24)
        row["hour_cos"] = np.cos(2 * np.pi * ts.hour / 24)
        row["month_sin"] = np.sin(2 * np.pi * ts.month / 12)
        row["month_cos"] = np.cos(2 * np.pi * ts.month / 12)
        row["dow_sin"] = np.sin(2 * np.pi * ts.dayofweek / 7)
        row["dow_cos"] = np.cos(2 * np.pi * ts.dayofweek / 7)

        lag_1h_ts = ts - pd.Timedelta(hours=1)
        lag_24h_ts = ts - pd.Timedelta(hours=24)
        lag_168h_ts = ts - pd.Timedelta(hours=168)

        row["lag_1h"] = extended.get(lag_1h_ts, extended.iloc[-1])
        row["lag_24h"] = extended.get(lag_24h_ts, extended.iloc[-1])
        row["lag_168h"] = extended.get(lag_168h_ts, extended.iloc[-1])

        window = extended.loc[:lag_1h_ts].tail(24)
        row["rolling_mean_24h"] = window.mean() if len(window) else extended.iloc[-1]
        row["rolling_std_24h"] = window.std() if len(window) > 1 else 0.0

        X_row = pd.DataFrame([row])[FEATURE_COLUMNS]
        pred = float(model.predict(X_row)[0])

        predictions.append({"datetime": ts.isoformat(), "predicted_load": pred})
        extended.loc[ts] = pred  # feed forward

    return pd.DataFrame(predictions)
