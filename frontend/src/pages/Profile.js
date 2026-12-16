import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import "./PageShell.css";
import "./Profile.css";

export default function Profile() {
  const { user, isLoggedIn } = useAuth();

  if (!isLoggedIn || !user) {
    return (
      <section className="card page profile-page">
        <h1>Profile</h1>
        <p>Sign in to see your account details and manage your experience.</p>
        <div className="profile-guest card">
          <p className="hint" style={{ margin: 0 }}>
            You are browsing as a guest.
          </p>
          <div className="row" style={{ marginTop: 14 }}>
            <Link className="btn" to="/login">
              Login
            </Link>
            <Link className="btn secondary" to="/signup">
              Sign up
            </Link>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="card page profile-page">
      <h1>Profile</h1>
      <p>Your VirtualGems account</p>

      <div className="profile-card card">
        <dl className="profile-dl">
          <div>
            <dt>Name</dt>
            <dd>{user.name || "—"}</dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>{user.email || "—"}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}
