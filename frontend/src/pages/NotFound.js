import { Link } from "react-router-dom";
import "./PageShell.css";

export default function NotFound() {
  return (
    <section className="card page">
      <h1>Page not found</h1>
      <p>The page you’re looking for doesn’t exist.</p>
      <Link className="btn" to="/">
        Go Home
      </Link>
    </section>
  );
}

