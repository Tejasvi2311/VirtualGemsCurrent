import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { loginAndStore } from "../services/auth";
import "./PageShell.css";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { refresh } = useAuth();
  const registered = location.state?.registered;
  const redirectTo = location.state?.from?.pathname || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setStatus("");
    if (!email.trim() || !password) {
      setError("Please enter email and password.");
      return;
    }

    setLoading(true);
    setStatus("Logging in...");
    try {
      await loginAndStore({ email: email.trim(), password });
      refresh();
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(err.message || "Login failed.");
    } finally {
      setLoading(false);
      setStatus("");
    }
  };

  return (
    <section className="card page">
      <h1>Login</h1>
      <p>Sign in to view your dashboard and saved preferences.</p>
      {registered ? <p className="hint upload-ok">Account created. You can log in now.</p> : null}
      {error ? <p className="hint upload-err">{error}</p> : null}

      <form className="form" onSubmit={onSubmit}>
        <div className="field">
          <label>Email</label>
          <input
            className="input"
            type="email"
            placeholder="nisha@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={loading}
          />
        </div>
        <div className="field">
          <label>Password</label>
          <input
            className="input"
            type="password"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={loading}
          />
        </div>
        <div className="row">
          <button className="btn" type="submit" disabled={loading}>
            {loading ? "Please wait..." : "Login"}
          </button>
          <span className="hint">{status}</span>
        </div>
      </form>
      <p className="hint">
        No account? <Link to="/signup">Signup</Link>
      </p>
    </section>
  );
}

