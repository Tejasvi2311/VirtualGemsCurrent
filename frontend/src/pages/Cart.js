import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import { createPaymentOrder, verifyPayment } from "../services/api";
import { getToken, getUser } from "../services/auth";
import { recordPayment } from "../utils/performanceTracker";
import "./PageShell.css";
import "./Cart.css";
import { resolveJewelryImageUrl } from "../utils/imageUrl";

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

function loadRazorpayScript() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) {
      resolve();
      return;
    }
    const existing = document.querySelector('script[src="https://checkout.razorpay.com/v1/checkout.js"]');
    if (existing) {
      existing.addEventListener("load", () => resolve());
      existing.addEventListener("error", () => reject(new Error("Failed to load Razorpay")));
      return;
    }
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Failed to load Razorpay"));
    document.body.appendChild(script);
  });
}

export default function Cart() {
  const { isLoggedIn } = useAuth();
  const { items, total, removeItem, setQty, clearCart } = useCart();
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [paymentStatus, setPaymentStatus] = useState(null);

  const handleCheckout = async () => {
    setPaymentStatus(null);
    const token = getToken();
    if (!isLoggedIn || !token) {
      setPaymentStatus({ type: "error", message: "Sign in to checkout." });
      return;
    }
    if (items.length === 0) {
      setPaymentStatus({ type: "error", message: "Your cart is empty." });
      return;
    }

    setCheckoutLoading(true);
    try {
      await loadRazorpayScript();
      const orderData = await createPaymentOrder(
        items.map((line) => ({ id: line.id, qty: line.qty })),
        token
      );

      const user = getUser();
      const options = {
        key: orderData.key_id,
        amount: orderData.order.amount,
        currency: orderData.order.currency || "INR",
        name: "VirtualGems",
        description: "Jewelry purchase",
        order_id: orderData.order.id,
        prefill: {
          name: user?.name || "",
          email: user?.email || "",
        },
        theme: { color: "#b8860b" },
        notes: {
          test_mode: "Use card 4111 1111 1111 1111, any future expiry, any CVV",
        },
        handler: async (response) => {
          try {
            const verified = await verifyPayment(
              {
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
              },
              token
            );
            if (verified.success) {
              clearCart();
              recordPayment(true);
              setPaymentStatus({
                type: "success",
                message: `Payment successful! ID: ${response.razorpay_payment_id}`,
              });
            } else {
              recordPayment(false);
              setPaymentStatus({
                type: "error",
                message: verified.message || "Payment verification failed.",
              });
            }
          } catch (err) {
            recordPayment(false);
            setPaymentStatus({
              type: "error",
              message: err.message || "Payment verification failed.",
            });
          } finally {
            setCheckoutLoading(false);
          }
        },
        modal: {
          ondismiss: () => {
            setCheckoutLoading(false);
            recordPayment(false);
            setPaymentStatus({ type: "error", message: "Payment cancelled." });
          },
        },
      };

      const rzp = new window.Razorpay(options);
      rzp.on("payment.failed", (response) => {
        setCheckoutLoading(false);
        recordPayment(false);
        setPaymentStatus({
          type: "error",
          message: response.error?.description || "Payment failed. Please try again.",
        });
      });
      rzp.open();
    } catch (err) {
      if (err.isAuthError || err.status === 401) {
        setPaymentStatus({
          type: "error",
          message: "Your login session expired. Please log in again to checkout.",
        });
      } else {
        const hint = err.data?.hint || err.data?.error;
        const message = hint
          ? err.data?.message
            ? `${err.data.message} ${hint}`
            : hint
          : err.message || "Could not start checkout.";
        setPaymentStatus({
          type: "error",
          message,
        });
      }
      setCheckoutLoading(false);
    }
  };

  return (
    <section className="card page cart-page">
      <h1>Cart</h1>
      <p>Review the pieces you have saved. Your bag stays on this device after you log out.</p>

      {paymentStatus ? (
        <div className={`cart-payment-status card cart-payment-status--${paymentStatus.type}`}>
          <p style={{ margin: 0 }}>{paymentStatus.message}</p>
        </div>
      ) : null}

      {!isLoggedIn ? (
        <div className="cart-notice card">
          <p className="hint" style={{ margin: 0 }}>
            Sign in to add items from the jewelry page. You can still view anything already saved
            in your bag.
          </p>
          <div className="row" style={{ marginTop: 12 }}>
            <Link className="btn" to="/login">
              Login
            </Link>
            <Link className="btn secondary" to="/signup">
              Sign up
            </Link>
          </div>
        </div>
      ) : null}

      {items.length === 0 ? (
        <div className="cart-empty card">
          <p className="hint" style={{ margin: 0 }}>
            Your cart is empty.
          </p>
          <Link className="btn" to="/jewelry" style={{ marginTop: 14 }}>
            Browse jewelry
          </Link>
        </div>
      ) : (
        <>
          <ul className="cart-list">
            {items.map((line) => (
              <li className="cart-line card" key={line.id}>
                <div className="cart-line__media">
                  {line.image ? (
                    <img src={resolveJewelryImageUrl(line.image)} alt="" />
                  ) : (
                    <div className="cart-line__ph">{line.name?.charAt(0) || "?"}</div>
                  )}
                </div>
                <div className="cart-line__body">
                  <div className="cart-line__title">{line.name}</div>
                  <div className="cart-line__meta">
                    {line.type ? <span>{line.type}</span> : null}
                    {line.style ? <span>{line.style}</span> : null}
                  </div>
                  <div className="cart-line__price">
                    {inr.format(line.price || 0)}
                    {line.qty > 1 ? (
                      <span className="cart-line__line-total">
                        {" "}
                        · {inr.format((line.price || 0) * line.qty)}
                      </span>
                    ) : null}
                  </div>
                  <div className="cart-line__qty">
                    <label>
                      Qty{" "}
                      <input
                        className="input cart-line__input"
                        type="number"
                        min={1}
                        value={line.qty}
                        onChange={(e) => setQty(line.id, e.target.value)}
                      />
                    </label>
                    <button
                      type="button"
                      className="btn secondary cart-line__remove"
                      onClick={() => removeItem(line.id)}
                    >
                      Remove
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>

          <div className="cart-summary card">
            <div className="cart-summary__row">
              <span>Subtotal</span>
              <strong>{inr.format(total)}</strong>
            </div>
            <div className="cart-summary__row cart-summary__total">
              <span>Total</span>
              <strong>{inr.format(total)}</strong>
            </div>
            <button
              type="button"
              className="btn cart-summary__checkout"
              onClick={handleCheckout}
              disabled={checkoutLoading || !isLoggedIn}
            >
              {checkoutLoading ? "Opening payment…" : "Checkout with Razorpay"}
            </button>
           
            {!isLoggedIn ? (
              <p className="hint cart-summary__hint">Sign in to complete checkout.</p>
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
