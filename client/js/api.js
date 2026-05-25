import { state } from "./state.js";

function authHeaders(extra = {}) {
  const headers = { ...extra };
  if (state.tokens?.access_token) {
    headers.Authorization = `Bearer ${state.tokens.access_token}`;
  }
  return headers;
}

export async function api(path, options = {}) {
  const response = await fetch(`${state.gateway}${path}`, {
    ...options,
    headers: authHeaders(options.headers || {}),
  });

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : await response.text();

  if (!response.ok) {
    const detail = typeof data === "object" ? data.detail || JSON.stringify(data) : data;
    throw new Error(detail || `HTTP ${response.status}`);
  }

  return data;
}

export async function apiJson(path, method, body) {
  return api(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
