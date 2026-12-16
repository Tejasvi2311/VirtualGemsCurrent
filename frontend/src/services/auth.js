import { apiPost } from "./api";

export const TOKEN_KEY = "virtualgems_token";
export const USER_KEY = "virtualgems_user";

export function saveAuth(token, user) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function getUser() {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export async function registerUser({ name, email, password }) {
  return apiPost("/api/register", { name, email, password });
}

export async function loginUser({ email, password }) {
  return apiPost("/api/login", { email, password });
}

export async function loginAndStore({ email, password }) {
  const data = await loginUser({ email, password });
  if (!data.token) throw new Error("No token returned from server");
  saveAuth(data.token, data.user);
  return data;
}
