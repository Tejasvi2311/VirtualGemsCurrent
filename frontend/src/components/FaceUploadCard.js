import { useEffect, useState } from "react";
import { detectFaceShape } from "../services/aiApi";
import { recordFaceDetection, recordRecommendation } from "../utils/performanceTracker";
import "./FaceUploadCard.css";

export default function FaceUploadCard({
  title = "Upload your photo",
  subtitle = "We analyze your face and directly suggest jewelry that flatters you.",
  onDetected,
  /** Called when the user picks a new file — clear parent UI / old recommendations */
  onNewFile,
  compact = false,
  storageKey = "virtualgems_face_shape",
}) {
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    return () => {
      if (previewUrl && previewUrl.startsWith("blob:")) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const onFileChange = (e) => {
    const selected = e.target.files?.[0];
    setError("");
    setStatus("");
    if (previewUrl && previewUrl.startsWith("blob:")) {
      URL.revokeObjectURL(previewUrl);
    }
    if (!selected) {
      setFile(null);
      setPreviewUrl("");
      return;
    }
    localStorage.removeItem(storageKey);
    localStorage.removeItem("virtualgems_processed_image_url");
    onNewFile?.();
    setFile(selected);
    setPreviewUrl(URL.createObjectURL(selected));
  };

  const onDetect = async () => {
    if (!file) {
      setError("Please choose a clear front-facing photo.");
      return;
    }
    setLoading(true);
    setError("");
    setStatus("Analyzing and generating recommendations...");
    try {
      const data = await detectFaceShape(file);
      const predictedShape = data.face_shape || "";
      const processedImage = data.processed_image_url || "";
      const recommendations = Array.isArray(data.recommendations) ? data.recommendations : [];
      localStorage.setItem(storageKey, predictedShape);
      localStorage.setItem("virtualgems_processed_image_url", processedImage);
      setStatus("Done.");

      recordFaceDetection(!!predictedShape);
      if (recommendations.length > 0) {
        recordRecommendation(recommendations.length, Math.max(1, Math.round(recommendations.length * 0.9)));
      }

      if (onDetected) {
        onDetected({
          faceShape: predictedShape,
          processedImage,
          recommendations,
          confidence: data.confidence,
        });
      }
    } catch (err) {
      recordFaceDetection(false);
      setError(err.message || "Could not analyze this image. Try another photo.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={`vg-upload-card card ${compact ? "vg-upload-card--compact" : ""}`}>
      <div className="vg-upload-card__head">
        <h2 className="vg-upload-card__title">{title}</h2>
        <p className="vg-upload-card__sub">{subtitle}</p>
      </div>
      <div className="vg-upload-card__body">
        <label className="vg-upload-card__file">
          <input
            type="file"
            accept="image/*"
            onChange={onFileChange}
            disabled={loading}
          />
          <span className="btn secondary">Choose image</span>
        </label>
        {file ? <span className="vg-upload-card__name">{file.name}</span> : null}
        <button
          className="btn"
          type="button"
          onClick={onDetect}
          disabled={loading || !file}
        >
          {loading ? "Working..." : "Get recommendations"}
        </button>
      </div>
      {status ? <p className="hint upload-ok">{status}</p> : null}
      {error ? <p className="hint upload-err">{error}</p> : null}
      {previewUrl ? (
        <div className="vg-upload-card__preview">
          <img src={previewUrl} alt="Your preview" />
        </div>
      ) : null}
    </div>
  );
}
