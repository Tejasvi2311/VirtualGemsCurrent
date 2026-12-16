// Live Performance Tracker for VirtualGems features
const STORAGE_KEY = "virtualgems_live_metrics_v2";

const defaultState = () => ({
  customizationTotal: 0,
  customizationSuccess: 0,
  paymentTotal: 0,
  paymentSuccess: 0,
  dbTotal: 0,
  dbSlaSuccess: 0,
  dbLatencies: [],
  faceTotal: 0,
  faceSuccess: 0,
  tryonTotal: 0,
  tryonStable: 0,
  recomTotal: 0,
  recomRelevant: 0,
  logs: ["Session initialized. Ready to track fresh user interactions."],
});

export function getMetricsState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return defaultState();
    return JSON.parse(raw);
  } catch (e) {
    return defaultState();
  }
}

export function saveMetricsState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    window.dispatchEvent(new Event("virtualgems_metrics_updated"));
  } catch (e) {
    console.error("Failed to save metrics state", e);
  }
}

export function resetTracker() {
  const fresh = defaultState();
  fresh.logs = [`[${new Date().toLocaleTimeString()}] Fresh account trial initialized. All counters reset to 0.`];
  saveMetricsState(fresh);
  return fresh;
}

export function addTrackerLog(msg) {
  const state = getMetricsState();
  const time = new Date().toLocaleTimeString();
  state.logs = [`[${time}] ${msg}`, ...(state.logs || [])].slice(0, 50);
  saveMetricsState(state);
}

export function recordCustomization(success = true) {
  const state = getMetricsState();
  state.customizationTotal += 1;
  if (success) state.customizationSuccess += 1;
  const rate = Math.round((state.customizationSuccess / state.customizationTotal) * 100);
  const time = new Date().toLocaleTimeString();
  state.logs = [
    `[${time}] 💎 Customization trial recorded: ${success ? "SUCCESS" : "FAILED"} (Current: ${state.customizationSuccess}/${state.customizationTotal} = ${rate}%)`,
    ...(state.logs || []),
  ].slice(0, 50);
  saveMetricsState(state);
}

export function recordPayment(success = true) {
  const state = getMetricsState();
  state.paymentTotal += 1;
  if (success) state.paymentSuccess += 1;
  const rate = Math.round((state.paymentSuccess / state.paymentTotal) * 100);
  const time = new Date().toLocaleTimeString();
  state.logs = [
    `[${time}] 💳 Payment transaction trial recorded: ${success ? "SUCCESS" : "FAILED"} (Current: ${state.paymentSuccess}/${state.paymentTotal} = ${rate}%)`,
    ...(state.logs || []),
  ].slice(0, 50);
  saveMetricsState(state);
}

export function recordDbQuery(latencyMs, isSuccess = true) {
  const state = getMetricsState();
  state.dbTotal += 1;
  if (latencyMs < 150 && isSuccess) state.dbSlaSuccess += 1; // SLA threshold
  state.dbLatencies = [latencyMs, ...(state.dbLatencies || [])].slice(0, 20);
  saveMetricsState(state);
}

export function recordFaceDetection(success = true) {
  const state = getMetricsState();
  state.faceTotal += 1;
  if (success) state.faceSuccess += 1;
  const rate = Math.round((state.faceSuccess / state.faceTotal) * 100);
  const time = new Date().toLocaleTimeString();
  state.logs = [
    `[${time}] 👤 Face detection trial recorded: ${success ? "SUCCESS" : "FAILED"} (Current: ${state.faceSuccess}/${state.faceTotal} = ${rate}%)`,
    ...(state.logs || []),
  ].slice(0, 50);
  saveMetricsState(state);
}

export function recordTryOnFrames(totalFrames = 30, stableFrames = 28) {
  const state = getMetricsState();
  state.tryonTotal += totalFrames;
  state.tryonStable += stableFrames;
  saveMetricsState(state);
}

export function recordRecommendation(totalRecs = 6, acceptedRecs = 1) {
  const state = getMetricsState();
  state.recomTotal += totalRecs;
  state.recomRelevant += acceptedRecs;
  const rate = Math.round((state.recomRelevant / state.recomTotal) * 100);
  const time = new Date().toLocaleTimeString();
  state.logs = [
    `[${time}] 🎯 Recommendation interaction recorded: +${acceptedRecs} relevant item(s) (Current: ${state.recomRelevant}/${state.recomTotal} = ${rate}%)`,
    ...(state.logs || []),
  ].slice(0, 50);
  saveMetricsState(state);
}
