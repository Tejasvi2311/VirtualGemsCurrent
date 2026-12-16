import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FilesetResolver, FaceLandmarker } from "@mediapipe/tasks-vision";
import { apiPost, API_BASE } from "../services/api";
import { fetchJewelryItems } from "../services/jewelryApi";
import { resolveJewelryImageUrl } from "../utils/imageUrl";
import { recordTryOnFrames } from "../utils/performanceTracker";
import "./PageShell.css";
import "./VirtualTryOn.css";

const MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";

function clamp(n, lo, hi) {
  return Math.max(lo, Math.min(hi, n));
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function lerpPoint(prev, next, t) {
  if (!prev) return next;
  if (!next) return prev;
  return { x: lerp(prev.x, next.x, t), y: lerp(prev.y, next.y, t) };
}

function itemTitle(item) {
  if (!item) return "";
  return `${item.name || "Item"}${item.type ? ` • ${item.type}` : ""}${
    item.style ? ` • ${item.style}` : ""
  }`;
}

function isImageUrl(s) {
  return (
    typeof s === "string" &&
    (/^https?:\/\//i.test(s) || s.startsWith("/") || s.startsWith("data:"))
  );
}

export default function VirtualTryOn() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const landmarkerRef = useRef(null);
  const rafRef = useRef(0);
  const lastVideoTimeRef = useRef(-1);
  const lastBackendAtRef = useRef(0);
  const lastRecsAtRef = useRef(0);
  const anchorsRef = useRef(null);
  const overlayImagesRef = useRef({ necklace: null });
  const frameCountRef = useRef(0);
  const stableFrameCountRef = useRef(0);
  const prevFacePosRef = useRef(null);
  const lastFrameTimeRef = useRef(0);

  const [cameraOn, setCameraOn] = useState(false);
  const [status, setStatus] = useState("Idle");
  const [error, setError] = useState("");
  const [catalog, setCatalog] = useState([]);
  const [allCatalog, setAllCatalog] = useState([]);
  const [recs, setRecs] = useState([]);
  const [faceShape, setFaceShape] = useState("");
  const [selectedNecklace, setSelectedNecklace] = useState(null);

  const [searchParams] = useSearchParams();
  const autostartRequested = searchParams.get("autostart") === "1";
  const itemOnlyRequested = searchParams.get("itemOnly") === "1";
  /** From Recommendations: show only that list + face-shape badge (not full catalog) */
  const recOnlyRequested = searchParams.get("recOnly") === "1";
  const showFaceShapeBadge = recOnlyRequested;
  const autostartDoneRef = useRef(false);

  const canDraw = useMemo(() => cameraOn && !!landmarkerRef.current, [cameraOn]);

  useEffect(() => {
    let cancelled = false;

    async function init() {
      setStatus("Loading MediaPipe...");
      setError("");
      try {
        const vision = await FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest/wasm"
        );
        if (cancelled) return;
        landmarkerRef.current = await FaceLandmarker.createFromOptions(vision, {
          baseOptions: { modelAssetPath: MODEL_URL },
          runningMode: "VIDEO",
          numFaces: 1,
          outputFaceBlendshapes: false,
          outputFacialTransformationMatrixes: false,
        });
        if (cancelled) return;
        setStatus("Ready");
      } catch (e) {
        if (cancelled) return;
        setStatus("Failed");
        setError(String(e?.message || e));
      }
    }

    init();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function loadCatalog() {
      try {
        let nextCatalog = [];
        let fullCatalog = [];

        if (recOnlyRequested) {
          try {
            const rawList = localStorage.getItem("virtualgems_tryon_rec_list");
            if (rawList) nextCatalog = JSON.parse(rawList) || [];
          } catch {
            nextCatalog = [];
          }
          const data = await fetchJewelryItems();
          if (cancelled) return;
          fullCatalog = data.items || [];
          localStorage.removeItem("virtualgems_tryon_rec_list");
          const shape = localStorage.getItem("virtualgems_tryon_face_shape");
          if (shape) {
            setFaceShape(shape);
            localStorage.removeItem("virtualgems_tryon_face_shape");
          }
        } else {
          const data = await fetchJewelryItems();
          if (cancelled) return;
          nextCatalog = data.items || [];
          fullCatalog = nextCatalog;
        }

        if (cancelled) return;
        setCatalog(nextCatalog);
        setAllCatalog(fullCatalog);
        setRecs(recOnlyRequested ? nextCatalog : []);
        let selectedFromRoute = false;

        const raw = localStorage.getItem("virtualgems_tryon_item");
        if (raw) {
          try {
            const parsed = JSON.parse(raw);
            const match =
              nextCatalog.find((x) => String(x.id) === String(parsed?.id)) || parsed;
            setSelectedNecklace(match);
            loadNecklaceImage(match?.image);
            selectedFromRoute = true;
          } catch {
            // ignore
          } finally {
            localStorage.removeItem("virtualgems_tryon_item");
          }
        }
        if (!selectedFromRoute && nextCatalog[0]) {
          setSelectedNecklace(nextCatalog[0]);
          loadNecklaceImage(nextCatalog[0]?.image);
        }
      } catch {
        // Still allow try-on without DB
      }
    }
    loadCatalog();
    return () => {
      cancelled = true;
    };
  }, [recOnlyRequested]);

  /* eslint-disable react-hooks/exhaustive-deps -- unmount cleanup; ref targets current video node */
  useEffect(() => {
    return () => {
      cancelAnimationFrame(rafRef.current);
      const v = videoRef.current;
      const stream = v?.srcObject;
      if (stream && typeof stream.getTracks === "function") {
        for (const t of stream.getTracks()) t.stop();
      }
    };
  }, []);
  /* eslint-enable react-hooks/exhaustive-deps */

  const startCamera = useCallback(async () => {
    setError("");
    setStatus("Starting camera...");
    try {
      const v = videoRef.current;
      if (v?.srcObject && typeof v.srcObject.getTracks === "function") {
        for (const t of v.srcObject.getTracks()) t.stop();
        v.srcObject = null;
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user" },
        audio: false,
      });
      if (!v) return;
      v.srcObject = stream;
      await v.play();
      setCameraOn(true);
      setStatus("Camera on");
    } catch (e) {
      setStatus("Camera error");
      setError(String(e?.message || e));
    }
  }, []);

  const stopCamera = useCallback(() => {
    cancelAnimationFrame(rafRef.current);
    const v = videoRef.current;
    const stream = v?.srcObject;
    if (stream && typeof stream.getTracks === "function") {
      for (const t of stream.getTracks()) t.stop();
    }
    if (v) v.srcObject = null;
    setCameraOn(false);
    setStatus("Camera off");
  }, []);

  useEffect(() => {
    if (!autostartRequested || autostartDoneRef.current) return;
    if (status !== "Ready") return;
    autostartDoneRef.current = true;
    startCamera();
  }, [autostartRequested, status, startCamera]);

  function ensureCanvasSize() {
    const v = videoRef.current;
    const c = canvasRef.current;
    if (!v || !c) return false;
    const w = v.videoWidth || 0;
    const h = v.videoHeight || 0;
    if (!w || !h) return false;
    if (c.width !== w) c.width = w;
    if (c.height !== h) c.height = h;
    return true;
  }

  async function maybeCallRecommendations(landmarks, w, h) {
    if (itemOnlyRequested || recOnlyRequested) return;
    const now = performance.now();
    if (now - lastRecsAtRef.current < 1200) return;
    lastRecsAtRef.current = now;
    try {
      const data = await apiPost("/api/ai/tryon/recommendations", {
        imageWidth: w,
        imageHeight: h,
        landmarks,
        limit: 8,
      });
      setRecs(data?.recommendations || []);
      setFaceShape(data?.face_shape || "");
    } catch {
      // backend may be offline
    }
  }

  function loadNecklaceImage(url) {
    if (!isImageUrl(url)) {
      overlayImagesRef.current.necklace = null;
      return;
    }
    const img = new Image();
    const resolved = resolveJewelryImageUrl(url);
    try {
      const imgUrl = new URL(resolved, window.location.href);
      const sameAsApp = imgUrl.origin === window.location.origin;
      const apiOrigin = new URL(API_BASE).origin;
      const sameAsApi = imgUrl.origin === apiOrigin;
      if (sameAsApp || sameAsApi) img.crossOrigin = "anonymous";
    } catch {
      // leave crossOrigin unset so external CDNs still load for canvas draw
    }
    img.onload = () => {
      overlayImagesRef.current.necklace = img;
    };
    img.onerror = () => {
      overlayImagesRef.current.necklace = null;
    };
    img.src = resolved;
  }

  function setAsNecklace(item) {
    setSelectedNecklace(item);
    loadNecklaceImage(item?.image);
  }

  async function maybeCallBackend(landmarks, w, h) {
    const now = performance.now();
    if (now - lastBackendAtRef.current < 150) return;
    lastBackendAtRef.current = now;
    try {
      const data = await apiPost("/api/ai/tryon/anchors", {
        imageWidth: w,
        imageHeight: h,
        landmarks,
      });
      const next = data?.anchors;
      if (!next) return;
      const prev = anchorsRef.current;
      anchorsRef.current = {
        leftEar: lerpPoint(prev?.leftEar, next.leftEar, 0.35),
        rightEar: lerpPoint(prev?.rightEar, next.rightEar, 0.35),
        neckCenter: lerpPoint(prev?.neckCenter, next.neckCenter, 0.35),
        sizes: data?.sizes || prev?.sizes || null,
      };
    } catch {
      // Keep last anchors; backend may be offline while developing.
    }
  }

  function drawFrame(faceLandmarks) {
    const c = canvasRef.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, c.width, c.height);

    // (Hidden) face points: we keep landmarks for anchoring only.

    // Jewelry overlay from backend anchors
    const a = anchorsRef.current;
    if (!a?.leftEar || !a?.rightEar || !a?.neckCenter) return;
    const earDist =
      ((a.rightEar.x - a.leftEar.x) ** 2 + (a.rightEar.y - a.leftEar.y) ** 2) **
      0.5;
    const scaleRef = clamp(a?.sizes?.earringRadius ?? 0.045 * earDist, 6, 40);
    const necklaceR = clamp(
      a?.sizes?.necklaceRadius ?? 0.6 * earDist,
      40,
      520
    );

    // Necklace only — tilt with cheek/ear line (proxy for neck roll); scale from ear + jaw span.
    const nc = a.neckCenter;
    const necklaceImg = overlayImagesRef.current.necklace;
    let tilt = Math.atan2(
      a.rightEar.y - a.leftEar.y,
      a.rightEar.x - a.leftEar.x
    );
    tilt = clamp(tilt, -0.28, 0.28);

    if (necklaceImg) {
      const nw = necklaceImg.naturalWidth || 1;
      const nh = necklaceImg.naturalHeight || 1;
      // Wider fit across shoulders / jaw line — avoid overly narrow overlay
      const minW = earDist * 1.08;
      const maxW = earDist * 1.45;
      const maxH = earDist * 1.82;
      let scale = Math.min(maxW / nw, maxH / nh);
      if (nw * scale < minW) scale = minW / nw;
      if (nh * scale > maxH) scale = maxH / nh;
      const w = nw * scale;
      const h = nh * scale;
      const drawX = nc.x - w / 2;
      const drawY = nc.y - h * 0.1;

      ctx.save();
      ctx.translate(nc.x, nc.y);
      ctx.rotate(tilt * 0.92);
      ctx.translate(-nc.x, -nc.y);
      ctx.drawImage(necklaceImg, drawX, drawY, w, h);
      ctx.restore();
    } else {
      ctx.save();
      ctx.translate(nc.x, nc.y);
      ctx.rotate(tilt * 0.92);
      ctx.translate(-nc.x, -nc.y);
      ctx.strokeStyle = "rgba(255, 205, 64, 0.95)";
      ctx.lineWidth = clamp(necklaceR * 0.04, 2, 10);
      ctx.beginPath();
      ctx.arc(nc.x, nc.y, necklaceR, Math.PI * 0.15, Math.PI * 0.85, false);
      ctx.stroke();
      ctx.fillStyle = "rgba(255, 205, 64, 0.95)";
      ctx.beginPath();
      ctx.arc(
        nc.x,
        nc.y + necklaceR * 0.22,
        clamp(scaleRef * 0.9, 6, 22),
        0,
        Math.PI * 2
      );
      ctx.fill();
      ctx.restore();
    }
  }

  function loop() {
    rafRef.current = requestAnimationFrame(loop);
    const v = videoRef.current;
    const landmarker = landmarkerRef.current;
    if (!v || !landmarker) return;
    if (!ensureCanvasSize()) return;

    const now = performance.now();
    if (v.currentTime === lastVideoTimeRef.current) return;
    const dt = now - (lastFrameTimeRef.current || now);
    lastFrameTimeRef.current = now;
    lastVideoTimeRef.current = v.currentTime;

    const result = landmarker.detectForVideo(v, now);
    const face = result?.faceLandmarks?.[0] || null;
    drawFrame(face);

    // Record performance frame metrics (batches of 30 frames ~ 1 sec)
    frameCountRef.current += 1;
    if (face) {
      const nose = face[1] || face[0];
      let isStable = false;
      if (prevFacePosRef.current && nose) {
        const dx = nose.x - prevFacePosRef.current.x;
        const dy = nose.y - prevFacePosRef.current.y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        
        // Face is stable if displacement jitter is small (<0.015) and frame-rate is >=24 FPS (dt <= 45ms)
        if (dist < 0.015 && (dt <= 45 || frameCountRef.current === 1)) {
          isStable = true;
        }
      } else if (nose) {
        isStable = true; // first frame in sequence is stable by default
      }
      
      prevFacePosRef.current = nose ? { x: nose.x, y: nose.y } : null;
      if (isStable) {
        stableFrameCountRef.current += 1;
      }

      maybeCallBackend(face, v.videoWidth, v.videoHeight);
      maybeCallRecommendations(face, v.videoWidth, v.videoHeight);
    } else {
      prevFacePosRef.current = null;
    }

    if (frameCountRef.current >= 30) {
      recordTryOnFrames(frameCountRef.current, stableFrameCountRef.current);
      frameCountRef.current = 0;
      stableFrameCountRef.current = 0;
    }
  }

  useEffect(() => {
    if (!canDraw) return;
    cancelAnimationFrame(rafRef.current);
    rafRef.current = requestAnimationFrame(loop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canDraw]);

  return (
    <section className="card page">
      <h1>Virtual try-on</h1>
      <p className="hint">
        Position your face in the frame. We overlay the selected necklace in real time. Allow
        camera access when your browser asks.
      </p>

      <div className="row" style={{ marginBottom: 12 }}>
        {!cameraOn ? (
          <button type="button" className="btn" onClick={startCamera}>
            Start camera
          </button>
        ) : (
          <button type="button" className="btn secondary" onClick={stopCamera}>
            Stop camera
          </button>
        )}
        <span className="pill">{status}</span>
        {showFaceShapeBadge && faceShape ? (
          <span className="pill">Face shape: {faceShape}</span>
        ) : null}
        {error ? <span className="pill tryonError">Error: {error}</span> : null}
      </div>

      <div className={`grid ${itemOnlyRequested ? "" : "two"} tryon-grid`}>
        <div className="card page">
          <h2 className="tryon-section-title">Preview</h2>
          <div className="tryonStage card">
            <video
              ref={videoRef}
              className="tryonVideo"
              playsInline
              muted
              autoPlay
            />
            <canvas ref={canvasRef} className="tryonCanvas" />
          </div>

          <div className="tryonSelection">
            <div className="tryonSelectionRow">
              <span className="pill">Necklace</span>
              {selectedNecklace?.image ? (
                <img
                  className="tryonThumb tryonThumb--selected"
                  src={resolveJewelryImageUrl(selectedNecklace.image)}
                  alt=""
                />
              ) : null}
              <span className="hint tryonSelectedText">
                {selectedNecklace ? itemTitle(selectedNecklace) : "None selected"}
              </span>
            </div>
          </div>

          {itemOnlyRequested ? (
            <div className="tryonSelectionCompact card">
              <div className="tryonItemTop">
                {selectedNecklace?.image ? (
                  <img
                    className="tryonThumb"
                    src={resolveJewelryImageUrl(selectedNecklace.image)}
                    alt=""
                  />
                ) : (
                  <div className="tryonThumb tryonThumb--placeholder">
                    {selectedNecklace?.name?.charAt(0) || "?"}
                  </div>
                )}
                <div className="tryonItemTitle tryonItemTitle--compact">
                  {selectedNecklace ? itemTitle(selectedNecklace) : "No selected item found"}
                </div>
              </div>
            </div>
          ) : null}
        </div>

        {!itemOnlyRequested ? (
          <div className="card page">
            {recOnlyRequested ? (
              <>
                <h2 className="tryon-section-title">Your recommendations</h2>
                <p className="hint">
                  Suggested for your face shape — tap to preview on the camera.
                </p>
                <div className="tryonList">
                  {catalog.length === 0 ? (
                    <p className="hint">No recommendation items to show.</p>
                  ) : null}
                  {catalog.map((item) => (
                    <article className="tryonItem card" key={`rec-${item.id}`}>
                      <div className="tryonItemMain">
                        <div className="tryonItemTop">
                          {item.image ? (
                            <img
                              className="tryonThumb"
                              src={resolveJewelryImageUrl(item.image)}
                              alt=""
                            />
                          ) : (
                            <div className="tryonThumb tryonThumb--placeholder">
                              {item.name?.charAt(0) || "?"}
                            </div>
                          )}
                          <div className="tryonItemTitle">{itemTitle(item)}</div>
                        </div>
                        <div className="tryonItemActions">
                          <button
                            type="button"
                            className="btn"
                            onClick={() => setAsNecklace(item)}
                          >
                            Use this necklace
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
                <h2 className="tryon-section-title tryon-section-title--spaced">
                  More from catalog
                </h2>
                <p className="hint">Other pieces you can also try on.</p>
                <div className="tryonList">
                  {allCatalog
                    .filter((x) => !catalog.some((r) => String(r.id) === String(x.id)))
                    .slice(0, 10)
                    .map((item) => (
                      <article className="tryonItem card" key={`extra-${item.id}`}>
                        <div className="tryonItemMain">
                          <div className="tryonItemTop">
                            {item.image ? (
                              <img
                                className="tryonThumb"
                                src={resolveJewelryImageUrl(item.image)}
                                alt=""
                              />
                            ) : (
                              <div className="tryonThumb tryonThumb--placeholder">
                                {item.name?.charAt(0) || "?"}
                              </div>
                            )}
                            <div className="tryonItemTitle">{itemTitle(item)}</div>
                          </div>
                          <div className="tryonItemActions">
                            <button
                              type="button"
                              className="btn"
                              onClick={() => setAsNecklace(item)}
                            >
                              Use this necklace
                            </button>
                          </div>
                        </div>
                      </article>
                    ))}
                </div>
              </>
            ) : (
              <>
                <h2 className="tryon-section-title">Jewelry catalog</h2>
                <p className="hint">Choose a piece to preview on the video.</p>
                <div className="tryonList">
                  {catalog.length === 0 ? (
                    <p className="hint">No items to show right now.</p>
                  ) : null}
                  {catalog.slice(0, 12).map((item) => (
                    <article className="tryonItem card" key={`cat-${item.id}`}>
                      <div className="tryonItemMain">
                        <div className="tryonItemTop">
                          {item.image ? (
                            <img
                              className="tryonThumb"
                              src={resolveJewelryImageUrl(item.image)}
                              alt=""
                            />
                          ) : (
                            <div className="tryonThumb tryonThumb--placeholder">
                              {item.name?.charAt(0) || "?"}
                            </div>
                          )}
                          <div className="tryonItemTitle">{itemTitle(item)}</div>
                        </div>
                        <div className="tryonItemActions">
                          <button
                            type="button"
                            className="btn"
                            onClick={() => setAsNecklace(item)}
                          >
                            Use this necklace
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>

                <h2 className="tryon-section-title tryon-section-title--spaced">
                  Suggested for you
                </h2>
                <p className="hint">Updates as we read your face in the camera view.</p>
                <div className="tryonList">
                  {recs.length === 0 ? (
                    <p className="hint">
                      Hold steady—suggestions appear once your face is visible.
                    </p>
                  ) : null}
                  {recs.map((item) => (
                    <article className="tryonItem card" key={`sug-${item.id}`}>
                      <div className="tryonItemMain">
                        <div className="tryonItemTop">
                          {item.image ? (
                            <img
                              className="tryonThumb"
                              src={resolveJewelryImageUrl(item.image)}
                              alt=""
                            />
                          ) : (
                            <div className="tryonThumb tryonThumb--placeholder">
                              {item.name?.charAt(0) || "?"}
                            </div>
                          )}
                          <div className="tryonItemTitle">{itemTitle(item)}</div>
                        </div>
                        <div className="tryonItemActions">
                          <button
                            type="button"
                            className="btn"
                            onClick={() => setAsNecklace(item)}
                          >
                            Use this necklace
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              </>
            )}
          </div>
        ) : null}
      </div>
    </section>
  );
}

