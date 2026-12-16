import { Link } from "react-router-dom";
import Navbar from "./Navbar";
import "./Layout.css";

export default function Layout({ children }) {
  return (
    <div className="vg-app">
      <Navbar />
      <main className="vg-main">
        <div className="container vg-main__inner">{children}</div>
      </main>
      <footer className="vg-footer">
        <div className="container vg-footer__grid">
          <div className="vg-footer__brand">
            <span className="vg-footer__mark" />
            <div>
              <div className="vg-footer__title">VirtualGems</div>
              <p className="vg-footer__tagline">
                Discover jewelry with personalized recommendations and live virtual try-on.
              </p>
            </div>
          </div>
          <div className="vg-footer__col">
            <div className="vg-footer__label">Explore</div>
            <Link to="/jewelry">Jewelry</Link>
            <Link to="/recommendations">Recommendations</Link>
            <Link to="/personalized">Personalized</Link>
            <Link to="/cart">Cart</Link>
            <Link to="/profile">Profile</Link>
          </div>
          <div className="vg-footer__col">
            <div className="vg-footer__label">Account</div>
            <Link to="/login">Login</Link>
            <Link to="/signup">Sign up</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
