import os
import tempfile
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
import pandas as pd
from dotenv import load_dotenv

import model_pipeline as mp
from diagnostics import grouped_forecast_metrics

load_dotenv()

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(APP_DIR, "data", "PJME_hourly.csv")

# Use temp directory for uploads (works on Render's ephemeral filesystem)
TEMP_DIR = tempfile.gettempdir()
UPLOAD_PATH = os.path.join(TEMP_DIR, "uploaded.csv")
UPLOAD_CACHE_PATH = os.path.join(TEMP_DIR, "uploaded_model_cache.joblib")

app = Flask(__name__)
CORS(app)

MODEL = None
DF_CLEAN = None
DF_FEATURED = None
METRICS = None
FEATURE_IMPORTANCE = None
DATASET_META = {
    "loaded": False,
    "filename": None,
    "datetime_col": None,
    "target_col": None,
}


def _dataset_not_ready_response():
    return jsonify({"error": "No dataset loaded. Upload a CSV file first."}), 409


def _infer_columns(csv_path):
    sample = pd.read_csv(csv_path, nrows=300)
    if sample.empty:
        raise ValueError("CSV file is empty.")

    datetime_col = None
    for col in sample.columns:
        parsed = pd.to_datetime(sample[col], errors="coerce")
        if parsed.notna().mean() >= 0.8:
            datetime_col = col
            break

    if datetime_col is None:
        raise ValueError("Could not infer a datetime column from the CSV.")

    target_col = None
    for col in sample.columns:
        if col == datetime_col:
            continue
        numeric = pd.to_numeric(sample[col], errors="coerce")
        if numeric.notna().mean() >= 0.8:
            target_col = col
            break

    if target_col is None:
        raise ValueError("Could not infer a numeric target column from the CSV.")

    return datetime_col, target_col


def _load_uploaded_dataset(csv_path, filename_hint):
    global MODEL, DF_CLEAN, DF_FEATURED, METRICS, FEATURE_IMPORTANCE, DATASET_META

    datetime_col, target_col = _infer_columns(csv_path)
    if os.path.exists(UPLOAD_CACHE_PATH):
        os.remove(UPLOAD_CACHE_PATH)

    MODEL, DF_CLEAN, DF_FEATURED, METRICS, FEATURE_IMPORTANCE = mp.train_or_load(
        csv_path, UPLOAD_CACHE_PATH, datetime_col, target_col
    )

    DATASET_META = {
        "loaded": True,
        "filename": filename_hint,
        "datetime_col": datetime_col,
        "target_col": target_col,
    }


@app.route("/api/status")
def status():
    if DF_CLEAN is None:
        return _dataset_not_ready_response()

    return jsonify({
        "rows": int(len(DF_CLEAN)),
        "start": DF_CLEAN.index.min().isoformat(),
        "end": DF_CLEAN.index.max().isoformat(),
        "last_load_mw": float(DF_CLEAN["load"].iloc[-1]),
    })


@app.route("/api/history")
def history():
    if DF_CLEAN is None:
        return _dataset_not_ready_response()

    hours = int(request.args.get("hours", 168))
    hours = max(1, min(hours, len(DF_CLEAN)))
    recent = DF_CLEAN.tail(hours)
    data = [
        {"datetime": ts.isoformat(), "load": float(val)}
        for ts, val in recent["load"].items()
    ]
    return jsonify(data)


@app.route("/api/forecast")
def forecast():
    if DF_FEATURED is None or MODEL is None:
        return _dataset_not_ready_response()

    horizon = int(request.args.get("horizon", 24))
    horizon = max(1, min(horizon, 168))
    forecast_df = mp.forecast_future(MODEL, DF_FEATURED, horizon)
    return jsonify(forecast_df.to_dict(orient="records"))


@app.route("/api/metrics")
def metrics():
    if METRICS is None:
        return _dataset_not_ready_response()

    return jsonify(METRICS)


@app.route("/api/metrics/breakdown")
def metric_breakdown():
    """Return held-out MAE, RMSE, and MAPE grouped by hour or weekday."""
    if DF_FEATURED is None or MODEL is None:
        return _dataset_not_ready_response()

    group_by = request.args.get("by", "hour").strip().lower()
    if group_by not in {"hour", "weekday"}:
        return jsonify({"error": "The 'by' parameter must be 'hour' or 'weekday'."}), 400

    _, test = mp.time_based_split(DF_FEATURED)
    predictions = MODEL.predict(test[mp.FEATURE_COLUMNS])
    try:
        result = grouped_forecast_metrics(test["load"], predictions, group_by)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result)


@app.route("/api/feature-importance")
def feature_importance():
    if FEATURE_IMPORTANCE is None:
        return _dataset_not_ready_response()

    return jsonify(FEATURE_IMPORTANCE)


@app.route("/api/dataset")
def dataset_status():
    return jsonify(DATASET_META)


@app.route("/api/upload-csv", methods=["POST"])
def upload_csv():
    if "file" not in request.files:
        return jsonify({"error": "Missing file field in request."}), 400

    uploaded = request.files["file"]
    if not uploaded.filename:
        return jsonify({"error": "No file selected."}), 400

    if not uploaded.filename.lower().endswith(".csv"):
        return jsonify({"error": "Only .csv files are supported."}), 400

    os.makedirs(TEMP_DIR, exist_ok=True)
    uploaded.save(UPLOAD_PATH)

    try:
        _load_uploaded_dataset(UPLOAD_PATH, uploaded.filename)
    except Exception as exc:
        return jsonify({"error": f"Failed to load CSV: {exc}"}), 400

    return jsonify({
        "message": "CSV uploaded and model loaded successfully.",
        **DATASET_META,
        "rows": int(len(DF_CLEAN)),
    })


@app.route("/api/example-csv")
def example_csv():
    if not os.path.exists(CSV_PATH):
        return jsonify({"error": "Example CSV is unavailable on this server."}), 404

    return send_file(
        CSV_PATH,
        mimetype="text/csv",
        as_attachment=True,
        download_name="example.csv",
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV") == "development"
    app.run(host="0.0.0.0", port=port, debug=debug, use_reloader=False)
