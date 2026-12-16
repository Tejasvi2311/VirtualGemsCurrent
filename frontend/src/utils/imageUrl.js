import { API_BASE } from "../services/api";

const publicUrlBase = (process.env.PUBLIC_URL || "").replace(/\/$/, "");

function appOrigin() {
  if (typeof window === "undefined") return "";
  return window.location.origin;
}

/**
 * Resolve jewelry image URLs for the React app.
 * - /uploads/...  → Flask (API_BASE) — files saved by the backend
 * - /jewelry-samples/... and other /public assets → this dev server (3000/3001), not :5000
 * - http://127.0.0.1:5000/jewelry-samples/... → same path on current origin (fixes broken DB links)
 */
export function resolveJewelryImageUrl(url) {
  if (!url || typeof url !== "string") return "";
  if (url.startsWith("data:")) return url;

  // Common mistake: CRA public files pointed at Flask port
  if (
    /^https?:\/\/(127\.0\.0\.1|localhost):5000\/jewelry-samples\//i.test(url)
  ) {
    try {
      const u = new URL(url);
      return `${appOrigin()}${publicUrlBase}${u.pathname}${u.search}`;
    } catch {
      return url;
    }
  }

  // Seed JSON may use :3000 while dev server runs on :3001 — keep same path on current origin
  if (
    /^https?:\/\/(127\.0\.0\.1|localhost):3000\/jewelry-samples\//i.test(url)
  ) {
    try {
      const u = new URL(url);
      return `${appOrigin()}${publicUrlBase}${u.pathname}${u.search}`;
    } catch {
      return url;
    }
  }

  if (/^https?:\/\//i.test(url)) return url;

  if (url.startsWith("/uploads/")) {
    return `${API_BASE}${url}`;
  }

  if (url.startsWith("/")) {
    return `${appOrigin()}${publicUrlBase}${url}`;
  }

  return url;
}

/** @deprecated use resolveJewelryImageUrl */
export const resolveBackendImageUrl = resolveJewelryImageUrl;
