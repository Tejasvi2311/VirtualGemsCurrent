import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { createPersonalizedTryOn, fetchPersonalizedHistory } from "../services/personalizedApi";
import { resolveJewelryImageUrl } from "../utils/imageUrl";
import { recordCustomization } from "../utils/performanceTracker";
import "./PageShell.css";
import "./PersonalizedTryOn.css";

export default function PersonalizedTryOn() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [file, setFile] = useState(null);
  const [prompt, setPrompt] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [resultUrl, setResultUrl] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [warning, setWarning] = useState("");
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);
  const [historyLoaded, setHistoryLoaded] = useState(false);

  const canShowHistory = useMemo(() => !!user?.id, [user?.id]);

  const onFileChange = (e) => {
    const selected = e.target.files?.[0];
    setError("");
    setWarning("");
    setStatus("");
    setResultUrl("");
    if (!selected) {
      setFile(null);
      setPreviewUrl("");
      return;
    }
    setFile(selected);
    setPreviewUrl(URL.createObjectURL(selected));
  };

  const onSubmit = async () => {
    if (!file) {
      setError("Please upload a PNG image first for best results.");
      return;
    }
    setLoading(true);
    setError("");
    setWarning("");
    setStatus("Preparing personalized jewelry...");
    try {
      const data = await createPersonalizedTryOn({
        imageFile: file,
        prompt,
        userId: user?.id || null,
      });
      const finalUrl = data?.image_url || data?.original_image_url || "";
      if (!finalUrl) throw new Error("No generated image URL returned.");
      setResultUrl(finalUrl);
      if (data?.warning) setWarning(data.warning);
      setStatus("Ready. Launching virtual try-on...");
      recordCustomization(true);

      const personalizedItem = {
        id: `personalized-${Date.now()}`,
        name: prompt?.trim() ? "Personalized design" : "Uploaded design",
        type: "custom",
        style: prompt?.trim() ? "AI edited" : "original",
        image: finalUrl,
        description: prompt?.trim() || "User uploaded jewelry reference",
      };
      localStorage.setItem("virtualgems_tryon_item", JSON.stringify(personalizedItem));
      navigate("/virtual-try-on?autostart=1&itemOnly=1");
    } catch (err) {
      setError(err?.message || "Personalized try-on failed.");
      setStatus("");
      recordCustomization(false);
      if (previewUrl) {
        setWarning("Falling back to your uploaded image for try-on.");
      }
    } finally {
      setLoading(false);
    }
  };

  const onTryPreviewFallback = () => {
    if (!previewUrl) return;
    const fallbackItem = {
      id: `personalized-fallback-${Date.now()}`,
      name: "Uploaded design",
      type: "custom",
      style: "original",
      image: previewUrl,
      description: "Fallback local image",
    };
    localStorage.setItem("virtualgems_tryon_item", JSON.stringify(fallbackItem));
    navigate("/virtual-try-on?autostart=1&itemOnly=1");
  };

  const loadHistory = async () => {
    if (!user?.id) return;
    setError("");
    try {
      const data = await fetchPersonalizedHistory(user.id);
      setHistory(data?.items || []);
      setHistoryLoaded(true);
    } catch (err) {
      setError(err?.message || "Could not load personalized history.");
    }
  };

  return (
    <section className="card page personalized-page">
      <h1>Personalized Jewelry Try-On</h1>
      <p className="hint">
        Upload a jewelry image (PNG recommended). Add a prompt only if you want AI editing later.
      </p>

      <div className="personalized-prototype-notice" role="note">
        <strong>Personalization Prototype:</strong> AI prompt-based personalization may not work at
        the moment because the external image-editing API limit may be unavailable. If AI editing
        is unavailable, your uploaded image will still open directly in Virtual Try-On.
      </div>

      <div className="personalized-form">
        <div className="field">
          <label>Reference jewelry image (PNG recommended)</label>
          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={onFileChange} />
          {file ? <div className="hint">Selected: {file.name}</div> : null}
        </div>

        <div className="field">
          <label>Optional prompt (for OpenAI image editing)</label>
          <input
            className="input"
            placeholder="e.g. make this pendant rose-gold with emerald accents"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
        </div>

        <div className="row">
          <button className="btn" type="button" onClick={onSubmit} disabled={loading || !file}>
            {loading ? "Processing..." : "Generate & Try On"}
          </button>
          {error && previewUrl ? (
            <button className="btn secondary" type="button" onClick={onTryPreviewFallback}>
              Try uploaded image
            </button>
          ) : null}
        </div>
      </div>

      {status ? <p className="hint upload-ok">{status}</p> : null}
      {warning ? <p className="hint">{warning}</p> : null}
      {error ? <p className="hint upload-err">{error}</p> : null}

      <div className="personalized-preview-grid">
        {previewUrl ? (
          <div className="personalized-preview card">
            <h2>Upload preview</h2>
            <img src={previewUrl} alt="Uploaded jewelry" />
          </div>
        ) : null}
        {resultUrl ? (
          <div className="personalized-preview card">
            <h2>Final image for try-on</h2>
            <img src={resolveJewelryImageUrl(resultUrl)} alt="Personalized jewelry" />
          </div>
        ) : null}
      </div>

      {canShowHistory ? (
        <div className="card page" style={{ marginTop: 16 }}>
          <div className="row">
            <h2 className="rec-subheading" style={{ margin: 0 }}>
              Your personalized history
            </h2>
            <button className="btn secondary" type="button" onClick={loadHistory}>
              {historyLoaded ? "Refresh history" : "Load history"}
            </button>
          </div>
          <div className="personalized-history">
            {historyLoaded && history.length === 0 ? (
              <p className="hint">No saved personalized designs yet.</p>
            ) : null}
            {history.map((item) => (
              <article className="personalized-history-item card" key={item.id}>
                <img
                  src={resolveJewelryImageUrl(item.edited_image_url || item.original_image_url)}
                  alt=""
                />
                <div>
                  <p className="hint">Prompt: {item.prompt || "N/A"}</p>
                  <p className="hint">Created: {item.created_at || "-"}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
