import os
import uuid

from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

upload_bp = Blueprint("upload", __name__, url_prefix="/api")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def _allowed_file(filename):
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


@upload_bp.route("/upload", methods=["POST"])
def upload_image():
    """Upload image and return public URL."""
    if "file" not in request.files:
        return jsonify({"message": "Missing file field 'file'"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"message": "No file selected"}), 400

    safe_name = secure_filename(file.filename)
    if not _allowed_file(safe_name):
        return jsonify({"message": "Invalid image type. Use png/jpg/jpeg/gif/webp"}), 400

    ext = safe_name.rsplit(".", 1)[1].lower()
    saved_name = f"{uuid.uuid4().hex}.{ext}"

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    file.save(os.path.join(upload_dir, saved_name))

    image_url = f"{request.host_url.rstrip('/')}/uploads/{saved_name}"
    return (
        jsonify(
            {
                "message": "Upload successful",
                "url": image_url,
                "filename": saved_name,
            }
        ),
        201,
    )
