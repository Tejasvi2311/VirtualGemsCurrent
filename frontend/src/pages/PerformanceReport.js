import React, { useState, useEffect } from "react";
import { getMetricsState, resetTracker } from "../utils/performanceTracker";
import "./PerformanceReport.css";

export default function PerformanceReport() {
  const [metricsState, setMetricsState] = useState(() => getMetricsState());

  useEffect(() => {
    const handleUpdate = () => {
      setMetricsState(getMetricsState());
    };
    window.addEventListener("virtualgems_metrics_updated", handleUpdate);
    return () => {
      window.removeEventListener("virtualgems_metrics_updated", handleUpdate);
    };
  }, []);

  const handleReset = () => {
    const fresh = resetTracker();
    setMetricsState(fresh);
  };

  const calcScore = (success, total) => {
    if (!total || total === 0) return "0.0";
    return ((success / total) * 100).toFixed(1);
  };

  const avgLatency = metricsState.dbLatencies && metricsState.dbLatencies.length > 0
    ? Math.round(metricsState.dbLatencies.reduce((a, b) => a + b, 0) / metricsState.dbLatencies.length)
    : 0;

  const metricsList = [
    {
      title: "Jewelry Customization",
      score: calcScore(metricsState.customizationSuccess, metricsState.customizationTotal),
      trials: `${metricsState.customizationSuccess} / ${metricsState.customizationTotal}`,
      formula: "Customization Success Rate (%) = (N_successful / N_total) × 100",
      details: "Evaluates AI customization generation, prompt adherence, structural preservation, and transparent PNG output.",
    },
    {
      title: "Payment Success Rate",
      score: calcScore(metricsState.paymentSuccess, metricsState.paymentTotal),
      trials: `${metricsState.paymentSuccess} / ${metricsState.paymentTotal}`,
      formula: "Payment Success Rate (%) = (Verified Orders / Total Checkouts) × 100",
      details: "Measures checkout transaction integrity and Razorpay signature verification success.",
    },
    {
      title: "Database Response / Efficiency",
      score: calcScore(metricsState.dbSlaSuccess, metricsState.dbTotal),
      trials: `${metricsState.dbSlaSuccess} / ${metricsState.dbTotal}`,
      formula: "Database Efficiency (%) = (Queries < 150ms / Total Queries) × 100",
      details: `Measures MySQL query latency SLA compliance. Average query time: ${avgLatency}ms.`,
    },
    {
      title: "Face Detection Accuracy",
      score: calcScore(metricsState.faceSuccess, metricsState.faceTotal),
      trials: `${metricsState.faceSuccess} / ${metricsState.faceTotal}`,
      formula: "Face Detection Accuracy (%) = [(TP + TN) / (TP + TN + FP + FN)] × 100",
      details: "Evaluates MediaPipe landmark precision and face shape classification on user photo uploads.",
    },
    {
      title: "Virtual Try-On Stability",
      score: calcScore(metricsState.tryonStable, metricsState.tryonTotal),
      trials: `${metricsState.tryonStable} / ${metricsState.tryonTotal}`,
      formula: "Try-On Stability (%) = (Stable Frames / Total Processed Frames) × 100",
      details: "Tracks webcam rendering stability (≥24 FPS) and low jitter displacement.",
    },
    {
      title: "Recommendation Relevance",
      score: calcScore(metricsState.recomRelevant, metricsState.recomTotal),
      trials: `${metricsState.recomRelevant} / ${metricsState.recomTotal}`,
      formula: "Recommendation Relevance (%) = (Accepted Recs / Displayed Recs) × 100",
      details: "Measures AI recommendation precision in matching catalog jewelry items to detected face shapes.",
    },
  ];

  return (
    <div className="simple-perf-page card page">
      <div className="simple-perf-header">
        <h1>Performance Report</h1>
        <p className="hint">
          Real-time calculated metrics based on active user trials for this fresh account session.
        </p>
      </div>

      <div className="simple-perf-actions">
        <button className="btn secondary" onClick={handleReset}>
          Reset Trial Metrics
        </button>
      </div>

      <div className="simple-perf-table-wrapper">
        <table className="simple-perf-table">
          <thead>
            <tr>
              <th>Feature Metric</th>
              <th>Mathematical Formulation</th>
              <th>Live Trials (Success / Total)</th>
              <th>Calculated Score</th>
            </tr>
          </thead>
          <tbody>
            {metricsList.map((item, index) => (
              <tr key={index}>
                <td>
                  <strong>{item.title}</strong>
                  <div className="hint" style={{ fontSize: "0.85rem", marginTop: "4px" }}>
                    {item.details}
                  </div>
                </td>
                <td>
                  <code>{item.formula}</code>
                </td>
                <td>{item.trials}</td>
                <td>
                  <span className="simple-score-tag">{item.score}%</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {metricsState.logs && metricsState.logs.length > 0 && (
        <div className="simple-perf-logs card" style={{ marginTop: "20px" }}>
          <h3>Activity Log</h3>
          <ul className="simple-log-list">
            {metricsState.logs.map((log, index) => (
              <li key={index}>{log}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
