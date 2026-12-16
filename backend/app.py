import os

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error

from config import Config
from routes.ai import ai_bp
from routes.auth import auth_bp
from routes.cart import cart_bp
from routes.jewelry import jewelry_bp
from routes.personalized import personalized_bp
from routes.upload import upload_bp


def create_app():
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    # Enable cross-origin requests for React frontend usage.
    CORS(app)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    @app.route("/", methods=["GET"])
    def home():
        return jsonify({"message": "VirtualGems backend running"}), 200

    # Simple helper to get a MySQL connection
    def get_db_connection():
        """Create and return a new MySQL connection using config values."""
        return mysql.connector.connect(
            host=app.config["MYSQL_HOST"],
            user=app.config["MYSQL_USER"],
            password=app.config["MYSQL_PASSWORD"],
            database=app.config["MYSQL_DB"],
        )

    @app.route("/api/db-test", methods=["GET"])
    def db_test():
        """Test route to check if the backend can connect to MySQL."""
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT DATABASE()")
            db_name = cursor.fetchone()[0]
            cursor.close()
            conn.close()
            return jsonify(
                {
                    "message": "Database connection successful",
                    "database": db_name,
                }
            ), 200
        except Error as e:
            # In a real app you might log this instead of returning full error
            return jsonify(
                {
                    "message": "Database connection failed",
                    "error": str(e),
                }
            ), 500

    @app.route("/uploads/<path:filename>", methods=["GET"])
    def serve_upload(filename):
        """Serve locally uploaded images."""
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    # Register feature blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(jewelry_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(personalized_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=True)
