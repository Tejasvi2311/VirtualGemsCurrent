import mysql.connector
import razorpay
from flask import Blueprint, current_app, jsonify, request
from razorpay.errors import BadRequestError, GatewayError, ServerError, SignatureVerificationError

from routes.auth import token_required
from routes.jewelry import ensure_jewelry_table_exists, get_db_connection

cart_bp = Blueprint("cart", __name__, url_prefix="/api/cart")

_PLACEHOLDER_SECRETS = frozenset(
    {"", "thisisasecretkey", "your_razorpay_test_secret", "xxxxxxxxxxxxxxxx"}
)


def _razorpay_config_error():
    """Return a user-facing hint when Razorpay is not configured."""
    key_id = current_app.config.get("RAZORPAY_KEY_ID") or ""
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET") or ""
    if not key_id or not key_secret:
        return (
            "Razorpay keys are missing. Open https://dashboard.razorpay.com/app/keys "
            "(Test Mode), copy Key ID and Key Secret into backend/.env as "
            "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET, then restart the Flask server."
        )
    if key_secret.lower() in _PLACEHOLDER_SECRETS or key_id.endswith("xxxxxxxxxxxx"):
        return (
            "Razorpay keys in backend/.env are still placeholders. "
            "Replace them with your real Test Mode Key ID and Secret from the Razorpay dashboard, "
            "then restart Flask."
        )
    return None


def _get_razorpay_client():
    return razorpay.Client(
        auth=(
            current_app.config["RAZORPAY_KEY_ID"],
            current_app.config["RAZORPAY_KEY_SECRET"],
        )
    )


def _fetch_cart_items_from_db(cart_lines):
    """Resolve cart lines against DB prices — never trust client-supplied amounts."""
    if not cart_lines:
        return [], 0

    ids = []
    qty_map = {}
    for line in cart_lines:
        try:
            item_id = int(line.get("id"))
        except (TypeError, ValueError):
            continue
        qty = max(1, int(line.get("qty") or 1))
        ids.append(item_id)
        qty_map[item_id] = qty_map.get(item_id, 0) + qty

    if not ids:
        return [], 0

    ensure_jewelry_table_exists()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    placeholders = ", ".join(["%s"] * len(set(ids)))
    cursor.execute(
        f"""
        SELECT id, name, type, style, image, price
        FROM jewelry_items
        WHERE id IN ({placeholders})
        """,
        tuple(set(ids)),
    )
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    resolved = []
    total_paise = 0
    for row in rows:
        item_id = row["id"]
        qty = qty_map.get(item_id, 1)
        price = float(row.get("price") or 0)
        if price <= 0:
            continue
        line_total_paise = int(round(price * 100)) * qty
        total_paise += line_total_paise
        resolved.append(
            {
                "id": item_id,
                "name": row["name"],
                "type": row["type"],
                "style": row["style"],
                "image": row.get("image") or "",
                "price": price,
                "qty": qty,
                "line_total": round(price * qty, 2),
            }
        )

    return resolved, total_paise


@cart_bp.route("/", methods=["GET"])
def cart_home():
    """Health check for cart routes."""
    return jsonify({"message": "Cart route working"}), 200


@cart_bp.route("/create-order", methods=["POST"])
@token_required
def create_order(token_data):
    """Create a Razorpay order from server-validated cart items."""
    payload = request.get_json(silent=True) or {}
    cart_lines = payload.get("items") or []
    if not cart_lines:
        return jsonify({"message": "Cart is empty"}), 400

    resolved_items, amount_paise = _fetch_cart_items_from_db(cart_lines)
    if not resolved_items:
        return jsonify({"message": "No valid items in cart"}), 400
    if amount_paise < 100:
        return jsonify({"message": "Order total must be at least ₹1"}), 400

    setup_error = _razorpay_config_error()
    if setup_error:
        return jsonify({"message": "Razorpay is not configured", "hint": setup_error}), 503

    try:
        client = _get_razorpay_client()
        order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "payment_capture": 1,
                "notes": {
                    "user_id": str(token_data.get("user_id") or ""),
                    "email": token_data.get("email") or "",
                },
            }
        )
    except BadRequestError as e:
        detail = str(e).strip()
        if "authentication" in detail.lower():
            hint = (
                "Razorpay rejected the API keys (Authentication failed). "
                "Use Test Mode Key ID and Key Secret from https://dashboard.razorpay.com/app/keys "
                "in backend/.env, then restart Flask."
            )
        else:
            hint = detail
        return jsonify(
            {"message": "Failed to create Razorpay order", "error": detail, "hint": hint}
        ), 502
    except (GatewayError, ServerError) as e:
        return jsonify(
            {
                "message": "Razorpay service unavailable",
                "error": str(e),
                "hint": "Try again in a moment.",
            }
        ), 502
    except Exception as e:
        return jsonify(
            {"message": "Failed to create Razorpay order", "error": str(e)}
        ), 500

    return (
        jsonify(
            {
                "message": "Order created",
                "key_id": current_app.config["RAZORPAY_KEY_ID"],
                "order": {
                    "id": order.get("id"),
                    "amount": order.get("amount"),
                    "currency": order.get("currency", "INR"),
                },
                "items": resolved_items,
                "total": round(amount_paise / 100, 2),
            }
        ),
        201,
    )


@cart_bp.route("/verify-payment", methods=["POST"])
@token_required
def verify_payment(token_data):
    """Verify Razorpay payment signature after checkout."""
    payload = request.get_json(silent=True) or {}
    order_id = (payload.get("razorpay_order_id") or "").strip()
    payment_id = (payload.get("razorpay_payment_id") or "").strip()
    signature = (payload.get("razorpay_signature") or "").strip()

    if not order_id or not payment_id or not signature:
        return jsonify({"message": "Missing payment verification fields"}), 400

    try:
        client = _get_razorpay_client()
        client.utility.verify_payment_signature(
            {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            }
        )
    except SignatureVerificationError:
        return jsonify({"message": "Payment verification failed", "success": False}), 400
    except Exception as e:
        return jsonify({"message": "Payment verification error", "error": str(e), "success": False}), 500

    return jsonify(
        {
            "message": "Payment successful",
            "success": True,
            "payment_id": payment_id,
            "order_id": order_id,
            "user_id": token_data.get("user_id"),
        }
    ), 200
