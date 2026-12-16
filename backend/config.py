import os

from dotenv import load_dotenv

# Load variables from .env into environment
load_dotenv()

# Folder where uploaded images are stored (inside backend)
_BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base Flask configuration for the VirtualGems backend.

    This uses environment variables so you don't hardcode secrets
    or database credentials in your code.
    """

    # Flask / JWT secret key
    SECRET_KEY = os.environ.get("JWT_SECRET", "virtualgems-dev-secret")
    JWT_EXPIRY_HOURS = int(os.environ.get("JWT_EXPIRY_HOURS", "168"))

    # MySQL connection details (from .env)
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "virtualgems")

    # Local file uploads
    UPLOAD_FOLDER = os.path.join(_BACKEND_DIR, "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB

    # Razorpay Test Mode keys — set both in backend/.env (dashboard.razorpay.com → API Keys)
    RAZORPAY_KEY_ID = (os.environ.get("RAZORPAY_KEY_ID") or "").strip()
    RAZORPAY_KEY_SECRET = (os.environ.get("RAZORPAY_KEY_SECRET") or "").strip()

    DEBUG = True
