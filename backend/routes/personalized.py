import os
import uuid

import mysql.connector
from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

personalized_bp = Blueprint("personalized", __name__, url_prefix="/api")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def _allowed_file(filename):
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def _db_connection():
    return mysql.connector.connect(
        host=current_app.config["MYSQL_HOST"],
        user=current_app.config["MYSQL_USER"],
        password=current_app.config["MYSQL_PASSWORD"],
        database=current_app.config["MYSQL_DB"],
    )


def _ensure_table():
    conn = _db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS personalized_jewelry (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NULL,
            original_image_url VARCHAR(500) NOT NULL,
            edited_image_url VARCHAR(500) NULL,
            prompt TEXT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    cur.close()
    conn.close()


def _save_upload_file(file_storage):
    safe_name = secure_filename(file_storage.filename or "")
    ext = safe_name.rsplit(".", 1)[1].lower()
    saved_name = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    save_path = os.path.join(upload_dir, saved_name)
    file_storage.save(save_path)
    image_url = f"{request.host_url.rstrip('/')}/uploads/{saved_name}"
    return saved_name, save_path, image_url


import io

def _save_bytes_to_upload(content_bytes, extension="png"):
    saved_name = f"{uuid.uuid4().hex}.{extension}"
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    save_path = os.path.join(upload_dir, saved_name)
    with open(save_path, "wb") as f:
        f.write(content_bytes)
    image_url = f"{request.host_url.rstrip('/')}/uploads/{saved_name}"
    return saved_name, save_path, image_url


def _remove_background(img_bytes):
    """
    Remove solid studio backgrounds and AI-generated checkerboard grid patterns
    from image bytes to return a pure transparent PNG containing ONLY the jewelry item.
    """
    try:
        from rembg import remove
        return remove(img_bytes)
    except Exception:
        pass

    try:
        from PIL import Image
        import cv2
        import numpy as np

        pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        np_img = np.array(pil_img)
        h, w = np_img.shape[:2]

        bgr = cv2.cvtColor(np_img, cv2.COLOR_RGBA2BGR)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

        # Flood fill from border seeds
        ff_mask = np.zeros((h + 2, w + 2), np.uint8)
        seeds = []
        for x in range(0, w, max(1, w // 20)):
            seeds.append((x, 0))
            seeds.append((x, h - 1))
        for y in range(0, h, max(1, h // 20)):
            seeds.append((0, y))
            seeds.append((w - 1, y))

        for seed in seeds:
            b, g, r = bgr[seed[1], seed[0]]
            # Check for neutral background (whites, grays, dark grays, checkerboards)
            if abs(int(r) - int(g)) < 30 and abs(int(g) - int(b)) < 30:
                cv2.floodFill(
                    bgr,
                    ff_mask,
                    seed,
                    (0, 0, 0),
                    loDiff=(40, 40, 40),
                    upDiff=(40, 40, 40),
                    flags=cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
                )

        bg_mask = (ff_mask[1:h+1, 1:w+1] == 255)

        # Additional pass for neutral checkerboard gray pixels or white studio background
        r_chan, g_chan, b_chan = np_img[:, :, 0], np_img[:, :, 1], np_img[:, :, 2]
        chroma = np.maximum(np.maximum(np.abs(r_chan - g_chan), np.abs(g_chan - b_chan)), np.abs(b_chan - r_chan))
        sat = hsv[:, :, 1]
        val = hsv[:, :, 2]

        # White studio background (RGB > 225) or gray checkerboard grid tiles (low chroma, low saturation, val < 220)
        white_studio = (r_chan > 225) & (g_chan > 225) & (b_chan > 225)
        checker_gray = (chroma < 15) & (sat < 30) & (val < 220) & (val > 25)

        np_img[bg_mask | white_studio | checker_gray, 3] = 0

        result_pil = Image.fromarray(np_img, mode="RGBA")
        out_buf = io.BytesIO()
        result_pil.save(out_buf, format="PNG")
        return out_buf.getvalue()
    except Exception:
        try:
            from PIL import Image
            import numpy as np
            img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
            data = np.array(img)
            r, g, b = data[:, :, 0], data[:, :, 1], data[:, :, 2]
            bg_mask = (r > 220) & (g > 220) & (b > 220)
            data[bg_mask, 3] = 0
            res = Image.fromarray(data, mode="RGBA")
            out = io.BytesIO()
            res.save(out, format="PNG")
            return out.getvalue()
        except Exception:
            return img_bytes


def _openai_edit_image(source_path, prompt):
    """
    Try OpenAI image editing if API key + package is configured.
    Returns: (edited_image_url or None, warning_message or None)
    """
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None, "OPENAI_API_KEY not configured."

    try:
        from openai import OpenAI
    except Exception:
        return None, "OpenAI SDK not installed."

    from PIL import Image

    temp_img_path = None

    try:
        # Prepare the image and mask using PIL
        with Image.open(source_path) as img:
            img = img.convert("RGBA")
            width, height = img.size
            new_size = max(width, height)

            # Pad original image to make it square
            square_img = Image.new("RGBA", (new_size, new_size), (0, 0, 0, 0))
            x = (new_size - width) // 2
            y = (new_size - height) // 2
            square_img.paste(img, (x, y))

            # Resize to 1024x1024 (OpenAI expects square images in 256, 512, or 1024)
            square_img = square_img.resize((1024, 1024), Image.Resampling.LANCZOS)

            # Save square image to a temp file
            temp_dir = os.path.dirname(source_path)
            temp_img_path = os.path.join(temp_dir, f"prep_img_{uuid.uuid4().hex}.png")
            square_img.save(temp_img_path, "PNG")

        client = OpenAI(api_key=api_key)

        system_prompt = f"""
You are a professional jewelry editor.

Edit ONLY the uploaded jewelry image.

IMPORTANT:

- Preserve the exact jewelry design, metal, and gemstones.
- Preserve the camera angle and lighting on the jewelry piece.
- Place the jewelry piece on a SOLID, UNIFORM PURE WHITE BACKGROUND (RGB 255, 255, 255).
- Absolute Requirement: Do NOT draw any checkerboard grid pattern, gray tiles, studio backdrop, or artificial transparency grid.
- Do not redesign the jewelry.
- Only apply this modification to the jewelry item:

{prompt}

Return the edited image on a pure solid white background.
"""

        with open(temp_img_path, "rb") as img_file:
            result = client.images.edit(
                model="gpt-image-1",
                image=img_file,
                prompt=system_prompt,
                size="1024x1024",
            )

        data = result.data

        if not data or not data[0].b64_json:
            return None, "OpenAI returned no image data."

        import base64
        img_bytes = base64.b64decode(data[0].b64_json)

        # Process output bytes to remove any solid background or residual grid and guarantee a pure transparent PNG
        processed_bytes = _remove_background(img_bytes)

        _, _, edited_url = _save_bytes_to_upload(
            processed_bytes,
            extension="png"
        )

        return edited_url, None

    except Exception as e:
        return None, str(e)
    finally:
        # Clean up temporary files
        if temp_img_path and os.path.exists(temp_img_path):
            try:
                os.remove(temp_img_path)
            except Exception:
                pass



# =====================================================================
# 💎 JEWELRY CUSTOMIZATION PERFORMANCE METRIC FORMULA:
# Success Rate (%) = (N_successful_customizations / N_total_customization_requests) * 100
#
# Confusion Matrix Definitions:
# - TP: Customization request succeeded with clear image and transparency.
# - TN: Invalid file format/empty inputs correctly rejected by the validator.
# - FP: OpenAI image edit returned error, timeout, or distortion.
# - FN: Valid image failed internally due to system crash or exception.
# =====================================================================

import time
from tools.performance_tracker import record_metric, calculate_tfidf, record_customization_request, validate_jewelry_image

@personalized_bp.route("/personalized", methods=["POST"])
def personalized():
    """
    POST /api/personalized
    form-data:
      - image: required
      - prompt: optional
      - user_id: optional
    """
    t_start = time.perf_counter()
    if "image" not in request.files:
        record_customization_request(None, None, None)
        return jsonify({"message": "Missing image field 'image'"}), 400

    image_file = request.files["image"]
    if not image_file or not image_file.filename:
        record_customization_request(None, None, None)
        return jsonify({"message": "No image selected"}), 400

    safe_name = secure_filename(image_file.filename)
    if not _allowed_file(safe_name):
        record_customization_request(None, None, None)
        return jsonify({"message": "Invalid image type. Use png/jpg/jpeg/webp"}), 400

    prompt = (request.form.get("prompt") or "").strip()
    user_id_raw = (request.form.get("user_id") or "").strip()
    user_id = None
    if user_id_raw:
        try:
            user_id = int(user_id_raw)
        except ValueError:
            user_id = None

    try:
        _saved, local_source_path, original_image_url = _save_upload_file(image_file)
    except Exception as e:
        record_customization_request(None, None, None)
        return jsonify({"message": "Failed to save file", "error": str(e)}), 500

    # Validate image before calling generative AI models
    is_valid, error_type, error_msg = validate_jewelry_image(local_source_path)
    if not is_valid:
        record_customization_request(local_source_path, prompt, None)
        return jsonify({"message": error_msg, "error_type": error_type}), 400

    edited_image_url = None
    warning = None
    if prompt:
        system_prompt = f"""
You are a professional jewelry editor.

Edit ONLY the uploaded jewelry image.

IMPORTANT:

- Preserve the exact jewelry design, metal, and gemstones.
- Preserve the camera angle and lighting on the jewelry piece.
- Place the jewelry piece on a SOLID, UNIFORM PURE WHITE BACKGROUND (RGB 255, 255, 255).
- Absolute Requirement: Do NOT draw any checkerboard grid pattern, gray tiles, studio backdrop, or artificial transparency grid.
- Do not redesign the jewelry.
- Only apply this modification to the jewelry item:

{prompt}

Return the edited image on a pure solid white background.
"""
        # Calculate TF-IDF score for the user prompt vs the API system prompt
        calculate_tfidf(prompt, system_prompt)

        edited_image_url, warning = _openai_edit_image(local_source_path, prompt)
        latency_s = time.perf_counter() - t_start
        # If customization fails or duration exceeds 50.0 seconds, record as failed
        if not edited_image_url or latency_s > 50.0:
            record_customization_request(local_source_path, prompt, None)
        else:
            record_customization_request(local_source_path, prompt, edited_image_url)
    else:
        # Request had no customization text prompt, treating as simple upload
        latency_s = time.perf_counter() - t_start
        if latency_s > 30.0:
            record_customization_request(local_source_path, prompt, None)
        else:
            record_customization_request(local_source_path, prompt, original_image_url)

    final_image_url = edited_image_url or original_image_url

    try:
        _ensure_table()
        conn = _db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO personalized_jewelry
              (user_id, original_image_url, edited_image_url, prompt)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, original_image_url, edited_image_url, prompt or None),
        )
        conn.commit()
        row_id = cur.lastrowid
        cur.close()
        conn.close()
    except Exception as e:
        record_customization_request(local_source_path, prompt, edited_image_url)
        return jsonify({"message": "Failed to save personalized metadata", "error": str(e)}), 500

    return (
        jsonify(
            {
                "message": "Personalized image ready",
                "id": row_id,
                "image_url": final_image_url,
                "original_image_url": original_image_url,
                "edited_image_url": edited_image_url,
                "prompt": prompt or None,
                "warning": warning,
            }
        ),
        201,
    )


@personalized_bp.route("/personalized/history", methods=["GET"])
def personalized_history():
    user_id_raw = (request.args.get("user_id") or "").strip()
    if not user_id_raw:
        return jsonify({"message": "user_id query param is required"}), 400
    try:
        user_id = int(user_id_raw)
    except ValueError:
        return jsonify({"message": "user_id must be an integer"}), 400

    _ensure_table()
    conn = _db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT id, user_id, original_image_url, edited_image_url, prompt, created_at
        FROM personalized_jewelry
        WHERE user_id = %s
        ORDER BY id DESC
        LIMIT 30
        """,
        (user_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    for row in rows:
        if row.get("created_at"):
            row["created_at"] = row["created_at"].isoformat()
    return jsonify({"items": rows, "count": len(rows)}), 200
