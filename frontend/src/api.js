const KEY = "retailiq-token";
export const token = {
  get: () => sessionStorage.getItem(KEY),
  set: (value) => sessionStorage.setItem(KEY, value),
  clear: () => sessionStorage.removeItem(KEY),
};

export async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`;
  const response = await fetch(path, { ...options, headers });
  const body = await response.json().catch(() => null);
  if (response.status === 401 && path !== "/api/auth/login") {
    token.clear();
    dispatchEvent(new Event("signed-out"));
  }
  if (!response.ok) {
    const detail = body?.detail;
    const message = typeof detail === "string" ? detail : Array.isArray(detail) && detail.every((d) => typeof d === "string") ? detail.join("\n") : null;
    throw new Error(message ?? `Request failed (${response.status}). Is the backend running?`);
  }
  return body;
}

export function getForecast(filters) {
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  return request(`/api/forecast?${params}`);
}

export function trainForecast() {
  return request("/api/forecast/run", { method: "POST" });
}

export function getReorder({ category, product_id, store_id }, leadTime) {
  const params = new URLSearchParams(
    Object.entries({ category, product_id, store_id, lead_time: leadTime }).filter(([, value]) => value)
  );
  return request(`/api/forecast/reorder?${params}`);
}

export function send(path, body, method = "POST") {
  return request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
}
