const rawApiBase = import.meta.env.VITE_API_BASE?.trim() ?? "https://load-forecast-app-5mad.onrender.com";

export const API_BASE = rawApiBase.replace(/\/+$/, "");

export function apiUrl(path) {
  return `${API_BASE}${path}`;
}

async function parseResponse(response) {
  const contentType = response.headers.get("content-type") || "";

  if (contentType.includes("application/json")) {
    return response.json();
  }

  return response.text();
}

export async function fetchJson(path, options) {
  const response = await fetch(apiUrl(path), options);
  const payload = await parseResponse(response);

  if (!response.ok) {
    const message =
      (payload && typeof payload === "object" && payload.error) ||
      (typeof payload === "string" && payload) ||
      `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return payload;
}
