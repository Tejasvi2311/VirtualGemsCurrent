import { Link } from "react-router-dom";
import "./Home.css";
import "./PageShell.css";

export default function Home() {
  return (
    <div className="home">
      <section className="home-hero card">
        <p className="home-eyebrow">Welcome to VirtualGems</p>
        <h1 className="home-title">Jewelry that fits your face—before you buy.</h1>
        <p className="home-lead">
          Browse curated pieces, see recommendations tailored to your face shape, and preview
          necklaces on camera with our built-in virtual try-on.
        </p>
        <div className="home-cta">
          <Link className="btn" to="/jewelry">
            Explore jewelry
          </Link>
          <Link className="btn secondary" to="/recommendations">
            Get recommendations
          </Link>
          <Link className="btn secondary" to="/personalized">
            Personalized
          </Link>
        </div>
      </section>

      <section className="home-steps">
        <h2 className="home-h2">How it works</h2>
        <div className="home-grid">
          <article className="home-step card">
            <div className="home-step__num">1</div>
            <h3>Browse or upload</h3>
            <p>
              Explore the jewelry catalog, or upload a photo on the Recommendations page so we can
              suggest styles that suit you.
            </p>
          </article>
          <article className="home-step card">
            <div className="home-step__num">2</div>
            <h3>See your picks</h3>
            <p>
              Recommendations appear as a focused set of pieces matched to your profile—not the
              full catalog.
            </p>
          </article>
          <article className="home-step card">
            <div className="home-step__num">3</div>
            <h3>Try on live</h3>
            <p>
              Tap Try on to open your camera and preview how each necklace looks on you in real
              time.
            </p>
          </article>
          <article className="home-step card">
            <div className="home-step__num">4</div>
            <h3>Save to cart</h3>
            <p>
              Sign in to add favorites to your cart. Your bag is saved on this device—even after
              you log out or close the site.
            </p>
          </article>
        </div>
      </section>

      <section className="home-ctaBand card">
        <div>
          <h2 className="home-h2 home-h2--tight">Ready to begin?</h2>
          <p className="home-muted">
            Create an account to save items to your cart, or sign in if you already have one.
          </p>
        </div>
        <div className="home-ctaBand__actions">
          <Link className="btn" to="/signup">
            Sign up
          </Link>
          <Link className="btn secondary" to="/login">
            Login
          </Link>
        </div>
      </section>
    </div>
  );
}
