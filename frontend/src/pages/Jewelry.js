import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import { fetchJewelryItems } from "../services/jewelryApi";
import { getToken } from "../services/auth";
import { resolveJewelryImageUrl } from "../utils/imageUrl";
import "./PageShell.css";
import "./Jewelry.css";

export default function Jewelry() {
  const navigate = useNavigate();
  const { isLoggedIn } = useAuth();
  const { addItem } = useCart();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [authNote, setAuthNote] = useState("");
  const [addedIds, setAddedIds] = useState({});

  useEffect(() => {
    let cancelled = false;

    async function loadItems() {
      setLoading(true);
      setError("");
      try {
        const data = await fetchJewelryItems();
        if (!cancelled) setItems(data.items || []);
      } catch (err) {
        if (!cancelled) setError(err.message || "Could not load jewelry right now.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadItems();
    return () => {
      cancelled = true;
    };
  }, []);

  const openTryOn = (item) => {
    localStorage.setItem("virtualgems_tryon_item", JSON.stringify(item));
    navigate("/virtual-try-on?autostart=1");
  };

  const handleAddToCart = (item) => {
    setAuthNote("");
    const token = getToken();
    if (!isLoggedIn || !token) {
      setAuthNote("Sign in to save items to your cart.");
      return;
    }
    addItem(item);
    setAddedIds((prev) => ({ ...prev, [item.id]: true }));
    setTimeout(() => {
      setAddedIds((prev) => {
        const next = { ...prev };
        delete next[item.id];
        return next;
      });
    }, 1800);
    setAuthNote("Added to your cart.");
    setTimeout(() => setAuthNote(""), 2200);
  };

  return (
    <section className="card page jewelry-page">
      <h1>Jewelry</h1>
      <p>
        Explore pieces from our catalog. Use <strong>Try on</strong> to open your camera
        instantly, or <strong>Add to cart</strong> when you are signed in.
      </p>

      {authNote ? (
        <div className="jewelry-banner card">
          <p className="hint" style={{ margin: 0 }}>
            {authNote}
          </p>
          {!isLoggedIn ? (
            <div className="row" style={{ marginTop: 10 }}>
              <button type="button" className="btn" onClick={() => navigate("/login")}>
                Login
              </button>
              <button type="button" className="btn secondary" onClick={() => navigate("/signup")}>
                Sign up
              </button>
            </div>
          ) : null}
        </div>
      ) : null}

      {loading ? <p className="hint">Loading…</p> : null}
      {error ? <p className="hint upload-err">{error}</p> : null}
      {!loading && !error && items.length === 0 ? (
        <p className="hint">No pieces available at the moment. Please check back soon.</p>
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
              </div>
              {item.price != null ? (
                <div className="jewelry-card__price">
                  {new Intl.NumberFormat("en-IN", {
                    style: "currency",
                    currency: "INR",
                    maximumFractionDigits: 0,
                  }).format(item.price)}
                </div>
              ) : null}
              <div className="jewelry-card__actions">
                <button type="button" className="btn" onClick={() => openTryOn(item)}>
                  Try on
                </button>
                <button
                  type="button"
                  className="btn secondary"
                  onClick={() => handleAddToCart(item)}
                >
                  {addedIds[item.id] ? "Added" : "Add to cart"}
                </button>
              </div>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
