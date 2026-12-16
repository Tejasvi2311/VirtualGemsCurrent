import "./PageShell.css";

export default function Dashboard() {
  return (
    <section className="card page">
      <h1>Dashboard</h1>
      <p className="muted">
        This is your personalized hub (recent uploads, recommended items, saved
        try-ons).
      </p>

      <div className="grid two">
        <div className="card page">
          <h1 style={{ fontSize: 18 }}>Your next step</h1>
          <p className="hint">Upload an image to detect face shape.</p>
          <div className="row">
            <span className="pill">Upload Image</span>
            <span className="pill">AI Analysis</span>
            <span className="pill">Recommendations</span>
          </div>
        </div>

        <div className="card page">
          <h1 style={{ fontSize: 18 }}>Status</h1>
          <p className="hint">
            Connect this page to your Flask endpoints next (auth + AI + jewelry).
          </p>
          <div className="row">
            <span className="pill">Backend: Flask</span>
            <span className="pill">DB: MySQL</span>
            <span className="pill">Auth: JWT</span>
          </div>
        </div>
      </div>
    </section>
  );
}

