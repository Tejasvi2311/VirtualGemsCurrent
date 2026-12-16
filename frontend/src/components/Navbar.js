import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import "./Navbar.css";

export default function Navbar() {
  const { user, isLoggedIn, logout } = useAuth();
  const { count } = useCart();
  const [open, setOpen] = useState(false);

  const close = () => setOpen(false);

  return (
    <header className="vg-nav">
      <div className="container vg-nav__inner">
        <NavLink className="vg-nav__brand" to="/" onClick={close}>
          <span className="vg-nav__brandMark" />
          <span>VirtualGems</span>
        </NavLink>

        <button
          type="button"
          className="vg-nav__burger"
          aria-expanded={open}
          aria-label="Menu"
          onClick={() => setOpen((v) => !v)}
        >
          <span />
          <span />
          <span />
        </button>

        <div className={`vg-nav__desktop`}>
          <nav className="vg-nav__links">
            <NavLink to="/" end>
              Home
            </NavLink>
            <NavLink to="/jewelry">Jewelry</NavLink>
            <NavLink to="/recommendations">Recommendations</NavLink>
            <NavLink to="/personalized">Personalized</NavLink>
            <NavLink to="/cart">
              Cart
              {count > 0 ? <span className="vg-nav__badge">{count}</span> : null}
            </NavLink>
            <NavLink to="/profile">Profile</NavLink>
          </nav>
          <div className="vg-nav__auth">
            {isLoggedIn ? (
              <>
                <span className="vg-nav__hello muted">
                  Hi{user?.name ? `, ${user.name.split(" ")[0]}` : ""}
                </span>
                <button type="button" className="btn secondary" onClick={logout}>
                  Log out
                </button>
              </>
            ) : (
              <>
                <Link className="btn secondary" to="/login">
                  Login
                </Link>
                <Link className="btn" to="/signup">
                  Sign up
                </Link>
              </>
            )}
          </div>
        </div>
      </div>

      {open ? (
        <>
          <button
            type="button"
            className="vg-nav__backdrop"
            aria-label="Close menu"
            onClick={close}
          />
          <div className="container vg-nav__sheet">
            <nav className="vg-nav__sheetLinks">
              <NavLink to="/" end onClick={close}>
                Home
              </NavLink>
              <NavLink to="/jewelry" onClick={close}>
                Jewelry
              </NavLink>
              <NavLink to="/recommendations" onClick={close}>
                Recommendations
              </NavLink>
              <NavLink to="/personalized" onClick={close}>
                Personalized
              </NavLink>
              <NavLink to="/cart" onClick={close}>
                Cart
                {count > 0 ? <span className="vg-nav__badge">{count}</span> : null}
              </NavLink>
              <NavLink to="/profile" onClick={close}>
                Profile
              </NavLink>
            </nav>
            <div className="vg-nav__sheetAuth">
              {isLoggedIn ? (
                <>
                  <span className="muted">
                    Hi{user?.name ? `, ${user.name.split(" ")[0]}` : ""}
                  </span>
                  <button
                    type="button"
                    className="btn secondary"
                    onClick={() => {
                      logout();
                      close();
                    }}
                  >
                    Log out
                  </button>
                </>
              ) : (
                <>
                  <Link className="btn secondary" to="/login" onClick={close}>
                    Login
                  </Link>
                  <Link className="btn" to="/signup" onClick={close}>
                    Sign up
                  </Link>
                </>
              )}
            </div>
          </div>
        </>
      ) : null}
    </header>
  );
}
