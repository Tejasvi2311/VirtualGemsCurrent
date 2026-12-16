import re
from datetime import datetime, timedelta
from functools import wraps

import bcrypt
import jwt
import mysql.connector
from flask import Blueprint, current_app, jsonify, request
from mysql.connector import Error
from tools.performance_tracker import reset_metrics

# Blueprint prefix is /api so routes become:
# POST /api/register
# POST /api/login
auth_bp = Blueprint("auth", __name__, url_prefix="/api")


def get_db_connection():
    """Create a new MySQL connection using app config values."""
    return mysql.connector.connect(
        host=current_app.config["MYSQL_HOST"],
        user=current_app.config["MYSQL_USER"],
        password=current_app.config["MYSQL_PASSWORD"],
        database=current_app.config["MYSQL_DB"],
    )


def ensure_users_table_exists():
    """Create users table if it does not exist.

    If the table already exists but is missing required columns (like password_hash),
    this will add them so your API keeps working.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(120) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    # If the table existed previously with a different schema, ensure key columns exist.
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'users'
        """,
        (current_app.config["MYSQL_DB"],),
    )
    existing_cols = {row[0] for row in cursor.fetchall()}

    if "password_hash" not in existing_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)")
    if "name" not in existing_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN name VARCHAR(100)")
    if "email" not in existing_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN email VARCHAR(120)")
    if "created_at" not in existing_cols:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
        )

    # Ensure email is unique (ignore if it already exists)
    try:
        cursor.execute("ALTER TABLE users ADD UNIQUE (email)")
    except Error:
        pass

    conn.commit()
    cursor.close()
    conn.close()


def token_required(route_function):
    """Decorator to protect routes that need a valid JWT token."""

    @wraps(route_function)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"message": "Token missing. Use Bearer token."}), 401

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return jsonify({"message": "Token missing. Use Bearer token."}), 401

        try:
            decoded = jwt.decode(
                token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"],
            )
            # Pass decoded token payload to protected route
            return route_function(decoded, *args, **kwargs)
        except jwt.ExpiredSignatureError:
            return jsonify({"message": "Token expired. Please login again."}), 401
        except jwt.InvalidTokenError:
            return jsonify({"message": "Invalid token."}), 401

    return wrapper


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user with hashed password."""
    reset_metrics()
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    if not name or not email or not password:
        return jsonify({"message": "name, email, and password are required"}), 400

    # Strict name format check
    if not re.match(r"^[a-zA-Z\s]{2,100}$", name):
        return jsonify({"message": "Invalid name format. Name must be at least 2 characters long and contain only letters and spaces."}), 400

    # Strict email format check
    if not re.match(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$", email) or (
        "@" in email and email.split("@")[1].split(".")[0].isdigit()
    ):
        return jsonify({"message": "Invalid email format (example: user@domain.com)."}), 400

    # Strict password strength check (minimum 6 characters, must contain at least one letter and one digit)
    if len(password) < 6 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return jsonify({"message": "Invalid password. Password must be at least 6 characters long and contain both letters and digits."}), 400

    try:
        ensure_users_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if email already exists
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        existing_user = cursor.fetchone()
        if existing_user:
            cursor.close()
            conn.close()
            return jsonify({"message": "Email already registered"}), 409

        # Hash password with bcrypt
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
            "utf-8"
        )

        cursor.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (%s, %s, %s)",
            (name, email, password_hash),
        )
        conn.commit()
        user_id = cursor.lastrowid

        cursor.close()
        conn.close()

        return (
            jsonify(
                {
                    "message": "User registered successfully",
                    "user": {"id": user_id, "name": name, "email": email},
                }
            ),
            201,
        )
    except Error as e:
        return jsonify({"message": "Registration failed", "error": str(e)}), 500


@auth_bp.route("/auth/register", methods=["POST"])
def register_alias():
    """Alias for clients calling POST /api/auth/register."""
    return register()


@auth_bp.route("/login", methods=["POST"])
def login():
    """Login user and return JWT token."""
    reset_metrics()
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    if not email or not password:
        return jsonify({"message": "email and password are required"}), 400

    try:
        ensure_users_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = %s",
            (email,),
        )
        row = cursor.fetchone()
        cursor.close()
        conn.close()

        if not row:
            return jsonify({"message": "Invalid username (email not registered)"}), 401

        user_id, name, user_email, password_hash = row
        is_password_valid = bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
        if not is_password_valid:
            return jsonify({"message": "Invalid password"}), 401

        token_payload = {
            "user_id": user_id,
            "email": user_email,
            "exp": datetime.utcnow() + timedelta(hours=current_app.config.get("JWT_EXPIRY_HOURS", 168)),
        }
        token = jwt.encode(
            token_payload,
            current_app.config["SECRET_KEY"],
            algorithm="HS256",
        )

        return jsonify(
            {
                "message": "Login successful",
                "token": token,
                "user": {"id": user_id, "name": name, "email": user_email},
            }
        ), 200
    except Error as e:
        return jsonify({"message": "Login failed", "error": str(e)}), 500


@auth_bp.route("/auth/login", methods=["POST"])
def login_alias():
    """Alias for clients calling POST /api/auth/login."""
    return login()


@auth_bp.route("/profile", methods=["GET"])
@token_required
def profile(token_data):
    """Protected route that returns current user profile using JWT token."""
    user_id = token_data.get("user_id")
    if not user_id:
        return jsonify({"message": "Invalid token payload"}), 401

    try:
        ensure_users_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email, created_at FROM users WHERE id = %s", (user_id,))
        row = cursor.fetchone()
        cursor.close()
        conn.close()

        if not row:
            return jsonify({"message": "User not found"}), 404

        user = {
            "id": row[0],
            "name": row[1],
            "email": row[2],
            "created_at": str(row[3]) if row[3] else None,
        }
        return jsonify({"message": "Profile fetched successfully", "user": user}), 200
    except Error as e:
        return jsonify({"message": "Failed to fetch profile", "error": str(e)}), 500


@auth_bp.route("/logout", methods=["POST"])
@token_required
def logout(_token_data):
    """Simple logout endpoint for JWT apps without server-side blacklist."""
    return jsonify({"message": "Logout successful. Remove token on frontend."}), 200
