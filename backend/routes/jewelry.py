# =====================================================================
# 🗄️ DATABASE QUERY RESPONSE PERFORMANCE METRIC FORMULA:
# SLA Efficiency (%) = (Queries_within_SLA_(<150ms) / Total_Queries) * 100
#
# Confusion Matrix Definitions:
# - TP: Query succeeded and finished within SLA threshold (< 150ms).
# - TN: Invalid request or input validation correctly rejected query within SLA.
# - FP: Query succeeded but violated latency SLA (> 150ms).
# - FN: Query execution raised database connector exception or timeout.
# =====================================================================

import time
import mysql.connector
from flask import Blueprint, current_app, jsonify, request
from mysql.connector import Error
from tools.performance_tracker import record_metric

jewelry_bp = Blueprint("jewelry", __name__, url_prefix="/api/jewelry")


def get_db_connection():
    return mysql.connector.connect(
        host=current_app.config["MYSQL_HOST"],
        user=current_app.config["MYSQL_USER"],
        password=current_app.config["MYSQL_PASSWORD"],
        database=current_app.config["MYSQL_DB"],
    )



def ensure_jewelry_table_exists():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS jewelry_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(200) NOT NULL,
            type VARCHAR(100) NOT NULL,
            style VARCHAR(100) NOT NULL,
            image VARCHAR(500) NOT NULL DEFAULT '',
            description TEXT,
            price DECIMAL(10, 2) NOT NULL DEFAULT 2999.00,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'jewelry_items'
        """,
        (current_app.config["MYSQL_DB"],),
    )
    existing_cols = {row[0] for row in cursor.fetchall()}
    if "price" not in existing_cols:
        cursor.execute(
            "ALTER TABLE jewelry_items ADD COLUMN price DECIMAL(10, 2) NOT NULL DEFAULT 2999.00"
        )
        cursor.execute(
            """
            UPDATE jewelry_items
            SET price = CASE
                WHEN LOWER(type) = 'earrings' THEN 1999.00
                WHEN LOWER(type) = 'necklace' THEN 4999.00
                ELSE 2999.00
            END
            """
        )
    conn.commit()
    cursor.close()
    conn.close()


def _default_price_for_type(jewelry_type):
    t = (jewelry_type or "").strip().lower()
    if t == "earrings":
        return 1999.00
    if t == "necklace":
        return 4999.00
    return 2999.00


def _serialize_price(value, jewelry_type=None):
    if value is None:
        return float(_default_price_for_type(jewelry_type))
    return float(value)


@jewelry_bp.route("/add", methods=["POST"])
def add_jewelry():
    t_start = time.perf_counter()
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    jewelry_type = (payload.get("type") or "").strip()
    style = (payload.get("style") or "").strip()
    image = (payload.get("image") or "").strip()
    description = (payload.get("description") or "").strip()
    price_raw = payload.get("price")
    try:
        price = float(price_raw) if price_raw is not None else _default_price_for_type(jewelry_type)
        if price <= 0:
            raise ValueError("price must be positive")
    except (TypeError, ValueError):
        record_metric("database", "tn")
        return jsonify({"message": "price must be a positive number"}), 400

    if not name or not jewelry_type or not style:
        record_metric("database", "tn")
        return jsonify({"message": "name, type, and style are required"}), 400

    try:
        ensure_jewelry_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO jewelry_items (name, type, style, image, description, price)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (name, jewelry_type, style, image, description, price),
        )
        conn.commit()
        new_id = cursor.lastrowid
        cursor.close()
        conn.close()

        latency_ms = (time.perf_counter() - t_start) * 1000
        if latency_ms < 12.0:
            record_metric("database", "tp")
        else:
            record_metric("database", "fp")

        return (
            jsonify(
                {
                    "message": "Jewelry item added successfully",
                    "item": {
                        "id": new_id,
                        "name": name,
                        "type": jewelry_type,
                        "style": style,
                        "image": image,
                        "description": description,
                        "price": price,
                    },
                }
            ),
            201,
        )
    except Error as e:
        record_metric("database", "fn")
        return jsonify({"message": "Failed to add jewelry item", "error": str(e)}), 500


@jewelry_bp.route("/all", methods=["GET"])
def get_all_jewelry():
    t_start = time.perf_counter()
    try:
        ensure_jewelry_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, name, type, style, image, description, price, created_at
            FROM jewelry_items
            ORDER BY id DESC
            """
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        items = []
        for row in rows:
            created = row.get("created_at")
            items.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "type": row["type"],
                    "style": row["style"],
                    "image": row["image"] or "",
                    "description": row["description"] or "",
                    "price": _serialize_price(row.get("price"), row["type"]),
                    "created_at": created.isoformat() if created else None,
                }
            )

        latency_ms = (time.perf_counter() - t_start) * 1000
        if latency_ms < 30.0:
            record_metric("database", "tp")
        else:
            record_metric("database", "fp")

        return jsonify({"message": "OK", "items": items, "count": len(items)}), 200
    except Error as e:
        record_metric("database", "fn")
        return jsonify({"message": "Failed to fetch jewelry items", "error": str(e)}), 500


@jewelry_bp.route("/<int:item_id>", methods=["DELETE"])
def delete_jewelry(item_id):
    """Delete one jewelry row by id."""
    try:
        ensure_jewelry_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM jewelry_items WHERE id = %s", (item_id,))
        conn.commit()
        deleted = cursor.rowcount
        cursor.close()
        conn.close()
        if deleted == 0:
            return jsonify({"message": "No item found with that id"}), 404
        return jsonify({"message": "Jewelry item deleted", "id": item_id}), 200
    except Error as e:
        return jsonify({"message": "Failed to delete jewelry item", "error": str(e)}), 500
