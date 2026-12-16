import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { detectFaceShape } from "../services/aiApi";
import { uploadImageFile } from "../services/uploadApi";
import "./PageShell.css";
import "./UploadImage.css";

export default function UploadImage() {
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [uploadedUrl, setUploadedUrl] = useState("");
  const [processedUrl, setProcessedUrl] = useState("");
  const [faceShape, setFaceShape] = useState("");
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
    setStatus("");
    setError("");
    setUploadedUrl("");
    setProcessedUrl("");
    setFaceShape("");

    if (previewUrl && previewUrl.startsWith("blob:")) {
      URL.revokeObjectURL(previewUrl);
    }

    if (!selected) {
      setFile(null);
      setPreviewUrl("");
      return;
    }

    setFile(selected);
    setPreviewUrl(URL.createObjectURL(selected));
  };

  const onUpload = async () => {
    if (!file) {
      setError("Please choose an image first.");
      return;
    }

    setLoading(true);
    setStatus("");
    setError("");
    try {
      const data = await uploadImageFile(file);
      setUploadedUrl(data.url || "");
      setStatus(data.message || "Upload successful.");
    } catch (err) {
      setError(err.message || "Upload failed.");
    } finally {
      setLoading(false);
    }
  };

  const onDetectFaceShape = async () => {
    if (!file) {
      setError("Please choose an image first.");
      return;
    }

    setLoading(true);
    setStatus("");
    setError("");
    try {
      const data = await detectFaceShape(file);
      const predictedShape = data.face_shape || "";
      const detectedImage = data.processed_image_url || "";

      setFaceShape(predictedShape);
      setProcessedUrl(detectedImage);
      setStatus(`Face shape detected: ${predictedShape}`);

      localStorage.setItem("virtualgems_face_shape", predictedShape);
      localStorage.setItem("virtualgems_processed_image_url", detectedImage);
      if (uploadedUrl) {
        localStorage.setItem("virtualgems_uploaded_image_url", uploadedUrl);
      }

      setTimeout(() => {
        navigate("/recommendations");
      }, 600);
    } catch (err) {
      setError(err.message || "Face shape detection failed.");
    } finally {
      setLoading(false);
    }
  };

  const displayPreview = processedUrl || uploadedUrl || previewUrl;

  return (
    <section className="card page upload-page">
      <h1>Upload image</h1>
      <p>
        Upload a clear front-facing photo. We use it to detect your face shape and guide jewelry
        recommendations.
      </p>

      <div className="form">
        <div className="field">
          <label>Choose an image</label>
          <input
            className="input"
            type="file"
            accept="image/*"
            onChange={onFileChange}
            disabled={loading}
          />
          {file ? <div className="hint">Selected: {file.name}</div> : null}
        </div>

        <div className="row">
          <button className="btn" type="button" onClick={onUpload} disabled={loading || !file}>
            {loading ? "Uploading..." : "Upload"}
          </button>
          <button
            className="btn secondary"
            type="button"
            onClick={onDetectFaceShape}
            disabled={loading || !file}
          >
            {loading ? "Please wait..." : "Detect Face Shape"}
          </button>
          {status ? <span className="hint upload-ok">{status}</span> : null}
        </div>
        {error ? <p className="hint upload-err">{error}</p> : null}
        {faceShape ? <p className="hint">Detected face shape: {faceShape}</p> : null}
        {uploadedUrl ? (
          <p className="hint">
            URL:{" "}
            <a href={uploadedUrl} target="_blank" rel="noreferrer">
              {uploadedUrl}
            </a>
          </p>
        ) : null}
      </div>

      {displayPreview ? (
        <div className="upload-preview card">
          <h2 className="upload-preview__title">
            {uploadedUrl ? "Preview (from server)" : "Preview (local)"}
          </h2>
          <img className="upload-preview__img" src={displayPreview} alt="Upload preview" />
        </div>
      ) : null}
    </section>
  );
}

