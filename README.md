# Load-forecast
# Grid Load Forecast Dashboard

A full-stack version of the Short-Term Load Forecasting project: a Flask API
serving a RandomForestRegressor trained on PJM hourly load data, and a React
dashboard styled like a grid-operator control room.

```
load-forecast-app/
├── backend/          Flask API + model pipeline
│   ├── app.py
│   ├── model_pipeline.py
│   ├── requirements.txt
│   └── data/PJME_hourly.csv
└── frontend/         React (Vite) dashboard
    ├── src/
    │   ├── hooks/          useForecastData, useInterval
    │   ├── components/     Header, LiveReadout, ForecastChart, MetricsPanel,
    │   │                   FeatureImportance, ControlPanel
    │   ├── App.jsx
    │   └── App.css
    └── package.json
```

## 1. Run the backend

```bash
cd backend
pip install -r requirements.txt
python app.py
```

First run trains the RandomForest on ~145k hourly rows (a minute or two) and
caches it to `model_cache.joblib`, so subsequent restarts are instant. It
serves on **http://localhost:5000**.

Endpoints:
| Route | What it returns |
|---|---|
| `GET /api/status` | row count, date range, latest known load |
| `GET /api/history?hours=168` | recent actual load |
| `GET /api/forecast?horizon=24` | recursive forecast beyond the last known hour |
| `GET /api/metrics` | MAE / RMSE / MAPE on the held-out test set |
| `GET /api/metrics/breakdown?by=hour` | Held-out MAE / RMSE / MAPE by hour (also supports `by=weekday`) |
| `GET /api/feature-importance` | RandomForest feature importances |

To point the app at a different PJM file from the Kaggle archive (e.g.
`AEP_hourly.csv`), edit `CSV_PATH`, `DATETIME_COL`, and `TARGET_COL` at the
top of `app.py`, drop the CSV in `backend/data/`, and delete
`model_cache.joblib` so it retrains.

## 2. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Opens on **http://localhost:5173**. It talks to the backend at
`http://localhost:5000` by default — override with a `.env` file containing
`VITE_API_BASE=http://your-host:5000` if needed.

## How the React hooks fit together

- **`useForecastData`** — the central data hook. On mount, and whenever the
  `horizon` or `historyHours` controls change, it fires all five API calls in
  parallel with `Promise.all` inside a `useCallback`, guarded by a request-id
  ref so a slow stale response can't clobber a newer one.
- **`useInterval`** — a reusable polling hook (ref-based, so the interval
  isn't torn down and rebuilt every render) that the data hook uses to
  refresh `status` + `history` on a timer, simulating a live meter feed.
- **`Header`** — its own local `useEffect` + `setInterval` for the ticking
  clock, deliberately independent of the data-polling loop.
- **`LiveReadout`** — `useMemo` to derive the current reading and its
  percent change vs. the same hour yesterday/last week without recomputing
  on every unrelated re-render.
- **`ForecastChart`** — `useMemo` to stitch the actual + forecast series
  into one continuous array for Recharts, splitting at "NOW".
- **`App`** — owns the `horizon` / `historyHours` / `pollMs` state and
  passes it down; `ControlPanel` is a fully controlled component.

## Design notes

The look is deliberately grounded in real grid-operator instrumentation: an
amber trace for actual load (the historic SCADA/phosphor-display color) that
turns into a dashed teal forecast trace at a "NOW" marker, plus a big
digital readout for the current MW value. Everything else — panels, type,
motion — stays quiet so that split is the one thing you remember.
