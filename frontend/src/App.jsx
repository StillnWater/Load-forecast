import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiUrl, fetchJson, API_BASE } from "./api.js";

const currencyFormatter = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
});

const decimalFormatter = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function formatDatetime(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatRange(status) {
  if (!status?.start || !status?.end) return "—";
  return `${formatDatetime(status.start)} to ${formatDatetime(status.end)}`;
}

function metricValue(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${currencyFormatter.format(Number(value))} MW`;
}

function percentageValue(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${decimalFormatter.format(Number(value))}%`;
}

function compactPercent(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${decimalFormatter.format(Number(value) * 100)}%`;
}

function mergeSeries(history, forecast) {
  const byDatetime = new Map();

  for (const point of history) {
    byDatetime.set(point.datetime, {
      datetime: point.datetime,
      actual: point.load,
      forecast: null,
    });
  }

  for (const point of forecast) {
    const existing = byDatetime.get(point.datetime) || {
      datetime: point.datetime,
      actual: null,
      forecast: null,
    };

    byDatetime.set(point.datetime, {
      ...existing,
      forecast: point.predicted_load,
    });
  }

  return [...byDatetime.values()].sort(
    (left, right) => new Date(left.datetime) - new Date(right.datetime),
  );
}

function App() {
  const [dataset, setDataset] = useState(null);
  const [status, setStatus] = useState(null);
  const [history, setHistory] = useState([]);
  const [forecast, setForecast] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [featureImportance, setFeatureImportance] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const fileInputRef = useRef(null);

  const refreshDashboard = async ({ silent = false } = {}) => {
    if (!silent) {
      setLoading(true);
    }

    setError("");

    try {
      const datasetMeta = await fetchJson("/api/dataset");
      setDataset(datasetMeta);

      if (!datasetMeta?.loaded) {
        setStatus(null);
        setHistory([]);
        setForecast([]);
        setMetrics(null);
        setFeatureImportance([]);
        setMessage("Upload a CSV or load the sample dataset to bring the model online.");
        return;
      }

      const [statusData, historyData, forecastData, metricsData, importanceData] =
        await Promise.all([
          fetchJson("/api/status"),
          fetchJson("/api/history?hours=168"),
          fetchJson("/api/forecast?horizon=24"),
          fetchJson("/api/metrics"),
          fetchJson("/api/feature-importance"),
        ]);

      setStatus(statusData);
      setHistory(historyData);
      setForecast(forecastData);
      setMetrics(metricsData);
      setFeatureImportance(importanceData);
      setMessage("Model loaded and ready.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load dashboard data.");
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    void refreshDashboard();
  }, []);

  const chartData = useMemo(() => mergeSeries(history, forecast), [history, forecast]);

  const latestActual = status?.last_load_mw ?? history.at(-1)?.load ?? null;
  const latestForecast = forecast.at(-1)?.predicted_load ?? null;
  const forecastStart = forecast[0]?.datetime ?? null;
  const datasetLoaded = Boolean(dataset?.loaded);
  const modelLabel = datasetLoaded
    ? `${dataset.filename || "uploaded dataset"} · ${dataset.datetime_col} → ${dataset.target_col}`
    : "No dataset loaded yet";

  const submitCsv = async (file) => {
    if (!file) return;

    setBusy(true);
    setError("");
    setMessage(`Uploading ${file.name}...`);

    try {
      const formData = new FormData();
      formData.append("file", file, file.name);

      await fetchJson("/api/upload-csv", {
        method: "POST",
        body: formData,
      });

      await refreshDashboard({ silent: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
      setMessage("");
    } finally {
      setBusy(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const loadSampleDataset = async () => {
    setBusy(true);
    setError("");
    setMessage("Loading sample dataset from the backend...");

    try {
      const response = await fetch(apiUrl("/api/example-csv"));
      if (!response.ok) {
        throw new Error(`Example CSV request failed with status ${response.status}`);
      }

      const blob = await response.blob();
      const sampleFile = new File([blob], "example.csv", { type: "text/csv" });
      await submitCsv(sampleFile);
    } catch (err) {
      setBusy(false);
      setError(err instanceof Error ? err.message : "Could not load the sample dataset.");
      setMessage("");
    }
  };

  const featureBars = featureImportance.map((item, index) => ({
    feature: item.feature,
    weight: Number((item.importance * 100).toFixed(2)),
    fill: index < 2 ? "#f2c879" : index < 6 ? "#63d0c7" : "#8aa5ff",
  }));

  return (
    <main className="shell">
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">Load Forecast Control Room</span>
          <h1>Deploy the frontend as a static site and point it at your Render API.</h1>
          <p>
            This dashboard reads its backend URL from <span>VITE_API_BASE</span>, loads the
            example PJM CSV when needed, and renders the current load, forecast, metrics, and
            feature importance in one pass.
          </p>
          <div className="hero-actions">
            <button className="primary" onClick={loadSampleDataset} disabled={busy}>
              Load sample dataset
            </button>
            <button className="secondary" onClick={() => refreshDashboard()} disabled={loading || busy}>
              Refresh data
            </button>
          </div>
          <div className="hero-meta">
            <span>{modelLabel}</span>
            <span>{API_BASE ? `API base: ${API_BASE}` : "API base: current origin"}</span>
          </div>
        </div>

        <div className="status-panel">
          <div className="status-panel__top">
            <span>Live load</span>
            <strong>{metricValue(latestActual)}</strong>
          </div>
          <div className="status-panel__grid">
            <div>
              <label>History window</label>
              <strong>{status?.rows ? `${currencyFormatter.format(status.rows)} hrs` : "—"}</strong>
            </div>
            <div>
              <label>Forecast horizon</label>
              <strong>{forecast.length ? `${forecast.length} hrs` : "—"}</strong>
            </div>
            <div>
              <label>Last actual</label>
              <strong>{formatDatetime(history.at(-1)?.datetime || status?.end)}</strong>
            </div>
            <div>
              <label>Next forecast</label>
              <strong>{metricValue(latestForecast)}</strong>
            </div>
          </div>
        </div>
      </section>

      <section className="toolbar card">
        <div>
          <span className="card-label">Dataset</span>
          <h2>{datasetLoaded ? "Model active" : "Waiting for CSV upload"}</h2>
          <p>{message || "Select a CSV file or let the app load the bundled example for you."}</p>
        </div>
        <div className="toolbar-actions">
          <label className="file-button" aria-disabled={busy}>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => submitCsv(event.target.files?.[0])}
              disabled={busy}
            />
            Upload CSV
          </label>
          <button className="secondary" onClick={loadSampleDataset} disabled={busy}>
            Use example CSV
          </button>
        </div>
      </section>

      {(loading || error) && (
        <section className="banner card">
          <strong>{loading ? "Loading dashboard..." : "Attention"}</strong>
          <span>{error || "Fetching the latest backend snapshot."}</span>
        </section>
      )}

      <section className="stats-grid">
        <article className="card stat-card">
          <span className="card-label">Date range</span>
          <strong>{formatRange(status)}</strong>
          <p>Historical series used to train and validate the model.</p>
        </article>
        <article className="card stat-card">
          <span className="card-label">MAE</span>
          <strong>{metrics?.mae != null ? metricValue(metrics.mae) : "—"}</strong>
          <p>Mean absolute error on the held-out test slice.</p>
        </article>
        <article className="card stat-card">
          <span className="card-label">RMSE</span>
          <strong>{metrics?.rmse != null ? metricValue(metrics.rmse) : "—"}</strong>
          <p>Root mean squared error for quick volatility context.</p>
        </article>
        <article className="card stat-card">
          <span className="card-label">MAPE</span>
          <strong>{metrics?.mape != null ? percentageValue(metrics.mape) : "—"}</strong>
          <p>Average percentage miss against the held-out target.</p>
        </article>
      </section>

      <section className="grid-two">
        <article className="card chart-card">
          <div className="card-heading">
            <div>
              <span className="card-label">Load profile</span>
              <h2>Actual and forecast series</h2>
            </div>
            <span className="card-chip">NOW {forecastStart ? formatDatetime(forecastStart) : "—"}</span>
          </div>
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.08)" vertical={false} />
                <XAxis
                  dataKey="datetime"
                  tickFormatter={(value) => new Date(value).toLocaleTimeString([], { hour: "numeric" })}
                  minTickGap={24}
                  stroke="rgba(255,255,255,0.55)"
                />
                <YAxis stroke="rgba(255,255,255,0.55)" width={56} tickFormatter={(value) => `${Math.round(value / 1000)}k`} />
                <Tooltip
                  labelFormatter={(value) => formatDatetime(value)}
                  formatter={(value, name) => [metricValue(value), name === "actual" ? "Actual load" : "Forecast"]}
                  contentStyle={{
                    background: "#09111d",
                    border: "1px solid rgba(255,255,255,0.12)",
                    borderRadius: 16,
                  }}
                />
                {forecastStart && <ReferenceLine x={forecastStart} stroke="#f2c879" strokeDasharray="4 4" />}
                <Line
                  type="monotone"
                  dataKey="actual"
                  stroke="#f2c879"
                  strokeWidth={2.5}
                  dot={false}
                  connectNulls={false}
                  name="actual"
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  stroke="#63d0c7"
                  strokeWidth={2.5}
                  strokeDasharray="7 5"
                  dot={false}
                  connectNulls={false}
                  name="forecast"
                />
                <Legend />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </article>

        <article className="card chart-card">
          <div className="card-heading">
            <div>
              <span className="card-label">Model signal</span>
              <h2>Feature importance</h2>
            </div>
            <span className="card-chip">Random forest</span>
          </div>
          <div className="chart-wrap chart-wrap--compact">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={featureBars} layout="vertical" margin={{ top: 8, right: 24, left: 8, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.08)" horizontal={false} />
                <XAxis type="number" stroke="rgba(255,255,255,0.55)" tickFormatter={(value) => `${value}%`} />
                <YAxis type="category" dataKey="feature" width={120} stroke="rgba(255,255,255,0.55)" />
                <Tooltip
                  formatter={(value) => [`${decimalFormatter.format(value)}%`, "Importance"]}
                  contentStyle={{
                    background: "#09111d",
                    border: "1px solid rgba(255,255,255,0.12)",
                    borderRadius: 16,
                  }}
                />
                <Bar dataKey="weight" radius={[0, 12, 12, 0]}>
                  {featureBars.map((entry) => (
                    <Cell key={entry.feature} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </article>
      </section>

      <section className="card note-card">
        <div>
          <span className="card-label">Deployment notes</span>
          <h2>Render-ready frontend behavior</h2>
        </div>
        <ul>
          <li>Build this app as a static site with Vite and publish the <code>dist</code> folder.</li>
          <li>Set <code>VITE_API_BASE</code> to the Flask service URL in Render.</li>
          <li>Use the sample CSV button to seed the backend if no dataset is loaded yet.</li>
        </ul>
      </section>
    </main>
  );
}

export default App;
