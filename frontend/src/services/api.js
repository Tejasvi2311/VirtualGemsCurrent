import { recordDbQuery } from "../utils/performanceTracker";

const API_BASE =
  process.env.REACT_APP_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:5000";

export async function apiPost(path, body, token) {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const startTime = performance.now();
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      credentials: "omit",
      mode: "cors",
    });
    recordDbQuery(Math.round(performance.now() - startTime), res.ok);
  } catch (fetchErr) {
    recordDbQuery(Math.round(performance.now() - startTime), false);
    throw fetchErr;
  }

  let data = {};
  try {
    data = await res.json();
  } catch {
    // non-json response
  }

  if (!res.ok) {
    const err = new Error(data.message || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    if (res.status === 401) err.isAuthError = true;
    throw err;
  }

  return data;
}

export async function apiGet(path, token) {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;

  const startTime = performance.now();
  let res;
  try {
    res = await fetch(url, {
      method: "GET",
      headers,
      credentials: "omit",
      mode: "cors",
    });
    recordDbQuery(Math.round(performance.now() - startTime), res.ok);
  } catch (fetchErr) {
    recordDbQuery(Math.round(performance.now() - startTime), false);
    throw fetchErr;
  }

  let data = {};
  try {
    data = await res.json();
  } catch {
    // non-json response
  }

  if (!res.ok) {
    const err = new Error(data.message || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    if (res.status === 401) err.isAuthError = true;
    throw err;
  }
  return data;
}

export async function apiUploadFile(path, file, fieldName = "file", token) {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const formData = new FormData();
  formData.append(fieldName, file);

  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;

  const startTime = performance.now();
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      headers,
      body: formData,
      credentials: "omit",
      mode: "cors",
    });
    recordDbQuery(Math.round(performance.now() - startTime), res.ok);
  } catch (err) {
    recordDbQuery(Math.round(performance.now() - startTime), false);
    throw err;
  }

  let data = {};
  try {
    data = await res.json();
  } catch {
    // non-json response
  }

  if (!res.ok) {
    const err = new Error(data.message || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    if (res.status === 401) err.isAuthError = true;
    throw err;
  }

  return data;
}

export async function apiUploadForm(path, formData) {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const startTime = performance.now();
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      body: formData,
      credentials: "omit",
      mode: "cors",
    });
    recordDbQuery(Math.round(performance.now() - startTime), res.ok);
  } catch (err) {
    recordDbQuery(Math.round(performance.now() - startTime), false);
    throw err;
  }

  let data = {};
  try {
    data = await res.json();
  } catch {
    // non-json response
  }

  if (!res.ok) {
    const err = new Error(data.message || `Request failed (${res.status})`);
    err.status = res.status;
    err.data = data;
    throw err;
  }

  return data;
}

export { API_BASE };

export async function createPaymentOrder(items, token) {
  return apiPost("/api/cart/create-order", { items }, token);
}

export async function verifyPayment(payload, token) {
  return apiPost("/api/cart/verify-payment", payload, token);
}
