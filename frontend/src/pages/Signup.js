import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { registerUser } from "../services/auth";
import "./PageShell.css";

export default function Signup() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setStatus("");
    if (!name.trim() || !email.trim() || !password) {
      setError("Please fill in name, email, and password.");
      return;
    }

    setLoading(true);
    setStatus("Creating account...");
    try {
      await registerUser({ name: name.trim(), email: email.trim(), password });
      navigate("/login", { state: { registered: true } });
    } catch (err) {
      setError(err.message || "Signup failed.");
    } finally {
      setLoading(false);
      setStatus("");
    }
  };

  return (
    <section className="card page">
      <h1>Signup</h1>
      <p>Create your VirtualGems account.</p>
      {error ? <p className="hint upload-err">{error}</p> : null}

      <form className="form" onSubmit={onSubmit}>
        <div className="field">
          <label>Name</label>
          <input
            className="input"
            placeholder="Nisha"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={loading}
          />
        </div>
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
            placeholder="Create a strong password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={loading}
          />
        </div>
        <div className="row">
          <button className="btn" type="submit" disabled={loading}>
            {loading ? "Please wait..." : "Signup"}
          </button>
          <span className="hint">{status}</span>
        </div>
      </form>
      <p className="hint">
        Already have an account? <Link to="/login">Login</Link>
      </p>
    </section>
  );
}

