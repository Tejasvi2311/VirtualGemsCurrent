import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import FaceUploadCard from "../components/FaceUploadCard";
import { useAuth } from "../context/AuthContext";
import { getRecommendations } from "../services/aiApi";
import { resolveJewelryImageUrl } from "../utils/imageUrl";
import "./PageShell.css";
import "./Jewelry.css";

export default function Recommendations() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const faceShapeKey = `virtualgems_face_shape_${user?.email || user?.id || "guest"}`;
  const [faceShape, setFaceShape] = useState("");
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const fromCurrentUser = localStorage.getItem(faceShapeKey) || "";
    setFaceShape(fromCurrentUser);
    setItems([]);
    setError("");
    setLoading(!!fromCurrentUser);
  }, [faceShapeKey]);

  const loadForShape = useCallback(async (shape) => {
    if (!shape) {
      setItems([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await getRecommendations(shape, 12);
      const ranked = data.recommendations || [];
      // Show strong matches first; fallback to weaker matches only if no strong ones exist.
      const highScore = ranked.filter((x) => Number(x?.match_score || 0) >= 2);
      const mediumScore = ranked.filter((x) => Number(x?.match_score || 0) >= 1);
      setItems(highScore.length ? highScore : mediumScore);
    } catch (err) {
      setError(err.message || "Could not load recommendations.");
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadForShape(faceShape);
  }, [faceShape, loadForShape]);

  const onUploadDetected = (payload) => {
    const shape = payload?.faceShape || "";
    const directItems = payload?.recommendations || [];
    setFaceShape(shape);
    if (directItems.length) {
      const highScore = directItems.filter((x) => Number(x?.match_score || 0) >= 2);
      const mediumScore = directItems.filter((x) => Number(x?.match_score || 0) >= 1);
      setItems(highScore.length ? highScore : mediumScore.length ? mediumScore : directItems);
      setLoading(false);
      setError("");
    }
  };

  const onNewPhoto = () => {
    setFaceShape("");
    setItems([]);
    setError("");
    setLoading(false);
  };

  const openTryOn = (item) => {
    localStorage.setItem("virtualgems_tryon_item", JSON.stringify(item));
    localStorage.setItem("virtualgems_tryon_rec_list", JSON.stringify(items));
    localStorage.setItem("virtualgems_tryon_face_shape", faceShape || "");
    navigate("/virtual-try-on?autostart=1&recOnly=1");
  };

  return (
    <div className="rec-page">
      <section className="card page">
        <h1>Recommendations</h1>
        <p>
          Upload a clear front-facing photo and we directly show your recommended pieces here. Only
          these recommendations appear in the row below (not the full catalog).
        </p>

        <FaceUploadCard
          title="Upload your photo"
          subtitle="Use good lighting, face the camera, and keep hair away from your jawline for best results."
          onDetected={onUploadDetected}
          onNewFile={onNewPhoto}
          storageKey={faceShapeKey}
        />

        <p className="hint" style={{ marginTop: 12 }}>
          Upload a photo above to generate personalized recommendations.
        </p>
      </section>

      <section className="card page">
        <h2 className="rec-subheading">Your recommended jewelry</h2>
        <p className="hint">
          These are shown as vertical cards in the same size as the jewelry page.
        </p>

        {loading ? <p className="hint">Loading recommendations…</p> : null}
        {error ? <p className="hint upload-err">{error}</p> : null}

        {!loading && !error && faceShape && items.length === 0 ? (
          <p className="hint">No recommendations for this profile yet.</p>
        ) : null}

        {!faceShape && !loading ? (
          <p className="hint">Recommendations will appear after you upload and analyze a photo.</p>
        ) : null}

        <div className="jewelry-grid">
          {items.map((item) => (
            <article className="card jewelry-card" key={item.id}>
              <div className="jewelry-card__imageWrap">
                {item.image ? (
                  <img
                    className="jewelry-card__image"
                    src={resolveJewelryImageUrl(item.image)}
                    alt={item.name}
                    loading="lazy"
                  />
                ) : (
                  <div className="jewelry-card__placeholder">
                    {item.name?.charAt(0) || "?"}
                  </div>
                )}
              </div>
              <div className="jewelry-card__body">
                <h2 className="jewelry-card__title">{item.name}</h2>
                <div className="jewelry-card__meta">
                  {item.type ? <span className="jewelry-tag">{item.type}</span> : null}
                  {item.style ? <span className="jewelry-tag">{item.style}</span> : null}
                  {item.match_score != null ? (
                    <span className="jewelry-tag">Match {Number(item.match_score).toFixed(2)}</span>
                  ) : null}
                </div>
                <div className="jewelry-card__actions">
                  <button type="button" className="btn" onClick={() => openTryOn(item)}>
                    Virtual try-on
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
