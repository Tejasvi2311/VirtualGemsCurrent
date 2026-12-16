

import logging
import os
import uuid
from math import dist, exp

import mysql.connector
from flask import Blueprint, current_app, jsonify, request
from tools.performance_tracker import record_metric, record_tryon_frame, update_face_confidence, record_recommendations_list

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

FACE_SHAPE_RULES = {
    "round": ["long", "drop", "dangle", "angular", "geometric", "v-shape", "linear"],
    "oval": ["stud", "hoop", "drop", "chandelier", "minimal", "statement", "classic", "pendant"],
    "square": ["round", "oval", "hoop", "curved", "drop", "soft", "circular", "organic"],
    "heart": ["teardrop", "chandelier", "drop", "delicate", "pear", "triangle", "inverted"],
    "diamond": ["stud", "oval", "short", "drop", "curved", "classic", "cluster", "linear"],
    "rectangle": ["round", "hoop", "cluster", "choker", "short", "wide", "layered", "collar"],
}

# Per-ratio weight in Gaussian scoring (higher = more influence).
RATIO_WEIGHTS = {
    "length_to_cheek_ratio": 5.0,
    "jaw_to_cheek_ratio": 0.45,
    "forehead_to_cheek_ratio": 0.55,
    "jaw_forehead_similarity": 0.9,
    "length_to_jaw_ratio": 2.0,
    "cheek_to_jaw_ratio": 0.9,
    "jaw_to_forehead_ratio": 0.7,
    "chin_to_jaw_ratio": 1.0,
    "cheekbone_prominence": 0.85,
    "forehead_jaw_delta": 0.9,
    "jawline_angularity": 1.0,
    "face_length_norm": 4.5,
    "face_width_norm": 3.5,
}

STYLE_MATCH_POINTS = 20
KEYWORD_MATCH_POINTS = 10
DESCRIPTION_MATCH_POINTS = 5


# Check if the uploaded image file has a valid extension.
def _allowed_file(filename):
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


# Create and return a connection to the MySQL database.
def _get_db_connection():
    return mysql.connector.connect(
        host=current_app.config["MYSQL_HOST"],
        user=current_app.config["MYSQL_USER"],
        password=current_app.config["MYSQL_PASSWORD"],
        database=current_app.config["MYSQL_DB"],
    )


# Standardize error message when AI dependencies (e.g. MediaPipe) fail to load.
def _ai_import_error_response(import_error):
    err = str(import_error)
    hint = (
        "Run the backend with the project venv Python, e.g. "
        "backend\\.venv\\Scripts\\python.exe app.py (Windows). "
        "If you use the system `python`, MediaPipe may fail when protobuf/tensorflow versions conflict."
    )
    if "runtime_version" in err or "protobuf" in err.lower():
        hint += (
            " Typical fix: use .venv, or upgrade protobuf (e.g. pip install -U protobuf) "
            "so it matches your installed tensorflow/mediapipe stack."
        )
    return (
        jsonify(
            {
                "message": "AI dependencies failed to load",
                "error": err,
                "hint": hint,
            }
        ),
        500,
    )


# Normalize string values for face shapes (e.g., mapping oblong to rectangle).
def _normalize_shape(shape):
    if not shape:
        return ""
    s = str(shape).strip().lower()
    if s == "oblong":
        return "rectangle"
    return s


# Safely extract x and y coordinates for a given landmark index.
def _get_landmark_point(points, idx):
    if isinstance(points, dict):
        pt = points.get(idx)
    else:
        pt = points[idx] if 0 <= idx < len(points) else None
    if not pt:
        raise KeyError(idx)
    return (float(pt["x"]), float(pt["y"]))


# Calculate facial measurements and key structural ratios from landmarks.
def _measure_face_geometry(points):
    """
    Compute facial measurements and ratios from MediaPipe landmarks.
    Landmarks: forehead=10, chin=152, cheeks=234/454, jaw=172/397, temples=127/356,
    chin width=149/378, lower jaw contour=176/400.
    """
    try:
        face_length = dist(_get_landmark_point(points, 10), _get_landmark_point(points, 152))
        cheekbone_width = dist(_get_landmark_point(points, 234), _get_landmark_point(points, 454))
        jaw_width = dist(_get_landmark_point(points, 172), _get_landmark_point(points, 397))
        forehead_width = dist(_get_landmark_point(points, 127), _get_landmark_point(points, 356))
        try:
            chin_width = dist(_get_landmark_point(points, 149), _get_landmark_point(points, 378))
        except KeyError:
            chin_width = jaw_width * 0.72
        left_cheek = _get_landmark_point(points, 234)
        right_cheek = _get_landmark_point(points, 454)
        left_jaw = _get_landmark_point(points, 172)
        right_jaw = _get_landmark_point(points, 397)
        chin = _get_landmark_point(points, 152)
    except KeyError as exc:
        return None, {"error": f"missing_landmark_{exc.args[0]}"}

    if cheekbone_width <= 0:
        return None, {"error": "invalid_cheekbone_width"}

    jaw_forehead_similarity = (
        min(jaw_width, forehead_width) / max(jaw_width, forehead_width)
        if max(jaw_width, forehead_width) > 0
        else 1.0
    )

    cheek_mid_y = (left_cheek[1] + right_cheek[1]) / 2.0
    jaw_mid_y = (left_jaw[1] + right_jaw[1]) / 2.0
    jawline_angularity = abs(jaw_mid_y - cheek_mid_y) / cheekbone_width if cheekbone_width > 0 else 0.0

    chin_to_jaw_ratio = chin_width / jaw_width if jaw_width > 0 else 1.0
    cheekbone_prominence = (
        (cheekbone_width - jaw_width) / cheekbone_width if cheekbone_width > 0 else 0.0
    )
    forehead_jaw_delta = (
        (forehead_width - jaw_width) / cheekbone_width if cheekbone_width > 0 else 0.0
    )

    measurements = {
        "face_length": round(face_length, 2),
        "face_width": round(cheekbone_width, 2),
        "cheekbone_width": round(cheekbone_width, 2),
        "jaw_width": round(jaw_width, 2),
        "forehead_width": round(forehead_width, 2),
        "chin_width": round(chin_width, 2),
    }

    ratios_raw = {
        "length_to_cheek_ratio": face_length / cheekbone_width,
        "jaw_to_cheek_ratio": jaw_width / cheekbone_width,
        "forehead_to_cheek_ratio": forehead_width / cheekbone_width,
        "jaw_to_forehead_ratio": jaw_width / forehead_width if forehead_width > 0 else 1.0,
        "jaw_forehead_similarity": jaw_forehead_similarity,
        "length_to_jaw_ratio": face_length / jaw_width if jaw_width > 0 else 1.0,
        "cheek_to_jaw_ratio": cheekbone_width / jaw_width if jaw_width > 0 else 1.0,
        "chin_to_jaw_ratio": chin_to_jaw_ratio,
        "cheekbone_prominence": cheekbone_prominence,
        "forehead_jaw_delta": forehead_jaw_delta,
        "jawline_angularity": jawline_angularity,
        # Normalized length/width signals (scale-invariant) for Round/Oval/Heart separation.
        "face_length_norm": face_length / cheekbone_width,
        "face_width_norm": cheekbone_width / face_length if face_length > 0 else 1.0,
    }
    ratios = {key: round(value, 4) for key, value in ratios_raw.items()}

    return {"measurements": measurements, "ratios": ratios, "ratios_raw": ratios_raw}, None


# Gaussian fit profiles: ratio_key -> (ideal_value, sigma)
SHAPE_PROFILES = {
    "oval": {
        "length_to_cheek_ratio": (1.42, 0.09),
        "face_length_norm": (1.42, 0.09),
        "face_width_norm": (0.70, 0.06),
        "jaw_to_cheek_ratio": (0.78, 0.10),
        "forehead_to_cheek_ratio": (0.95, 0.10),
        "jaw_forehead_similarity": (0.92, 0.08),
        "length_to_jaw_ratio": (1.82, 0.18),
        "chin_to_jaw_ratio": (0.72, 0.08),
        "cheekbone_prominence": (0.10, 0.08),
        "forehead_jaw_delta": (0.02, 0.06),
        "jawline_angularity": (0.06, 0.04),
    },
    "round": {
        "length_to_cheek_ratio": (1.10, 0.06),
        "face_length_norm": (1.10, 0.06),
        "face_width_norm": (0.91, 0.05),
        "jaw_to_cheek_ratio": (0.92, 0.08),
        "forehead_to_cheek_ratio": (0.93, 0.08),
        "jaw_forehead_similarity": (0.95, 0.06),
        "cheek_to_jaw_ratio": (1.05, 0.06),
        "chin_to_jaw_ratio": (0.88, 0.07),
        "cheekbone_prominence": (0.04, 0.05),
        "forehead_jaw_delta": (-0.01, 0.05),
        "jawline_angularity": (0.03, 0.03),
    },
    "square": {
        "length_to_cheek_ratio": (1.26, 0.07),
        "jaw_to_cheek_ratio": (0.94, 0.06),
        "forehead_to_cheek_ratio": (0.96, 0.06),
        "jaw_forehead_similarity": (0.97, 0.04),
        "jaw_to_forehead_ratio": (0.98, 0.06),
        "chin_to_jaw_ratio": (0.82, 0.06),
        "cheekbone_prominence": (0.02, 0.04),
        "forehead_jaw_delta": (0.01, 0.04),
        "jawline_angularity": (0.02, 0.03),
    },
    "heart": {
        "length_to_cheek_ratio": (1.32, 0.10),
        "face_length_norm": (1.32, 0.10),
        "face_width_norm": (0.76, 0.07),
        "jaw_to_cheek_ratio": (0.68, 0.08),
        "forehead_to_cheek_ratio": (1.10, 0.07),
        "jaw_forehead_similarity": (0.72, 0.08),
        "jaw_to_forehead_ratio": (0.78, 0.08),
        "chin_to_jaw_ratio": (0.58, 0.07),
        "cheekbone_prominence": (0.14, 0.07),
        "forehead_jaw_delta": (0.14, 0.06),
        "jawline_angularity": (0.08, 0.05),
    },
    "diamond": {
        "length_to_cheek_ratio": (1.40, 0.09),
        "jaw_to_cheek_ratio": (0.74, 0.07),
        "forehead_to_cheek_ratio": (0.84, 0.07),
        "jaw_forehead_similarity": (0.86, 0.07),
        "cheek_to_jaw_ratio": (1.22, 0.07),
        "chin_to_jaw_ratio": (0.62, 0.07),
        "cheekbone_prominence": (0.22, 0.06),
        "forehead_jaw_delta": (-0.04, 0.05),
        "jawline_angularity": (0.10, 0.05),
    },
    "rectangle": {
        "length_to_cheek_ratio": (1.62, 0.08),
        "face_length_norm": (1.62, 0.08),
        "face_width_norm": (0.62, 0.06),
        "jaw_to_cheek_ratio": (0.84, 0.08),
        "forehead_to_cheek_ratio": (0.88, 0.08),
        "jaw_forehead_similarity": (0.90, 0.07),
        "length_to_jaw_ratio": (2.10, 0.15),
        "chin_to_jaw_ratio": (0.70, 0.08),
        "cheekbone_prominence": (0.08, 0.06),
        "forehead_jaw_delta": (0.03, 0.06),
        "jawline_angularity": (0.07, 0.04),
    },
}


# Compute standard Gaussian probability score for face shape matching.
def _gaussian_fit(value, ideal, sigma):
    if sigma <= 0:
        return 0.0
    return exp(-0.5 * ((value - ideal) / sigma) ** 2)


# Sort shape classifications descending by their score.
def _rank_shape_scores(shape_scores):
    return sorted(shape_scores.items(), key=lambda row: row[1], reverse=True)


# Adjust scores by applying heuristics for specific shapes (like Heart and Round).
def _apply_shape_adjustments(shape_scores, ratios_raw):
    """
    Rule-based boosts/penalties after base Gaussian scoring.
    Prevents Heart from winning on narrow jaw alone; foregrounds face length.
    """
    l2c = ratios_raw["length_to_cheek_ratio"]
    j2c = ratios_raw["jaw_to_cheek_ratio"]
    f2c = ratios_raw["forehead_to_cheek_ratio"]
    cheek_prom = ratios_raw["cheekbone_prominence"]

    adjusted = dict(shape_scores)
    round_boost = 0.0
    heart_penalty = 0.0
    diamond_boost = 0.0
    oval_boost = 0.0
    rectangle_boost = 0.0

    # Rule 1: compact face with a relatively wide jaw → strongly favor Round.
    if l2c < 1.15 and j2c > 0.75:
        round_boost = 0.28
        adjusted["round"] = min(1.0, adjusted.get("round", 0) + round_boost)

    # Rule 2: elongated face → boost Oval and Rectangle.
    if l2c > 1.28:
        oval_boost = 0.14
        rectangle_boost = 0.12
        adjusted["oval"] = min(1.0, adjusted.get("oval", 0) + oval_boost)
        adjusted["rectangle"] = min(1.0, adjusted.get("rectangle", 0) + rectangle_boost)

    # Rule 3: Heart requires BOTH wide forehead AND narrow jaw.
    if not (f2c > 1.08 and j2c < 0.75):
        heart_penalty += 0.30
        adjusted["heart"] = max(0.0, adjusted.get("heart", 0) - 0.30)

    # Rule 4: forehead not clearly wider than cheeks → penalize Heart further.
    if f2c < 1.05:
        heart_penalty += 0.18
        adjusted["heart"] = max(0.0, adjusted.get("heart", 0) - 0.18)

    # Short faces are rarely Heart — extra guard when length is compact.
    if l2c < 1.15:
        heart_penalty += 0.20
        adjusted["heart"] = max(0.0, adjusted.get("heart", 0) - 0.20)
        adjusted["round"] = min(1.0, adjusted.get("round", 0) + 0.10)

    # Rule 5 prep: boost Diamond when cheekbones dominate (applied at winner selection too).
    if cheek_prom > 0.18:
        diamond_boost = 0.08
        adjusted["diamond"] = min(1.0, adjusted.get("diamond", 0) + diamond_boost)

    for shape in adjusted:
        adjusted[shape] = round(adjusted[shape], 4)

    debug = {
        "round_boost": round(round_boost, 4),
        "heart_penalty": round(heart_penalty, 4),
        "diamond_boost": round(diamond_boost, 4),
        "oval_boost": round(oval_boost, 4),
        "rectangle_boost": round(rectangle_boost, 4),
    }
    return adjusted, debug


# Verify if forehead and jaw ratios meet the minimum rules for Heart shape.
def _heart_qualifies(ratios_raw):
    """Heart is only eligible when forehead dominance AND narrow jaw are both present."""
    return (
        ratios_raw["forehead_to_cheek_ratio"] > 1.08
        and ratios_raw["jaw_to_cheek_ratio"] < 0.75
    )


# Resolve tiebreaker rules between Heart and Diamond shape categories.
def _resolve_heart_diamond_winner(shape, shape_scores, ratios_raw):
    """Rule 5: prefer Diamond over Heart when scores are close and cheeks are prominent."""
    heart_score = shape_scores.get("heart", 0)
    diamond_score = shape_scores.get("diamond", 0)
    cheek_prom = ratios_raw["cheekbone_prominence"]

    if shape == "heart" and (heart_score - diamond_score) < 0.12 and cheek_prom > 0.18:
        return "diamond", "diamond_over_heart_prominence"
    return shape, None


# Address close-score ambiguities for borderline face shape classifications.
def _apply_shape_tiebreakers(shape, shape_scores, ratios_raw):
    """Resolve ambiguous pairs using explicit tie-break rules."""
    l2c = ratios_raw.get("length_to_cheek_ratio", 1.3)
    close = lambda a, b: abs(shape_scores.get(a, 0) - shape_scores.get(b, 0)) < 0.05

    if close("heart", "oval") and shape in ("heart", "oval"):
        return "oval"
    if close("heart", "round") and shape in ("heart", "round") and l2c < 1.20:
        return "round"
    if close("oval", "round") and shape in ("oval", "round"):
        return "oval" if l2c >= 1.20 else "round"
    if l2c < 1.15 and shape == "heart":
        return "round"
    return shape


# Score all face shapes by calculating Gaussian fits and applying heuristics.
def _score_all_shapes(ratios_raw):
    shape_scores = {}
    for shape, profile in SHAPE_PROFILES.items():
        weighted_sum = 0.0
        weight_total = 0.0
        for key, (ideal, sigma) in profile.items():
            val = ratios_raw.get(key)
            if val is None:
                continue
            weight = RATIO_WEIGHTS.get(key, 1.0)
            weighted_sum += weight * _gaussian_fit(val, ideal, sigma)
            weight_total += weight
        shape_scores[shape] = round(weighted_sum / weight_total, 4) if weight_total else 0.0

    shape_scores, adjustment_debug = _apply_shape_adjustments(shape_scores, ratios_raw)

    ranked = _rank_shape_scores(shape_scores)
    best_shape, best_score = ranked[0]

    if best_shape == "heart" and not _heart_qualifies(ratios_raw):
        ranked_no_heart = [(s, sc) for s, sc in ranked if s != "heart"]
        if ranked_no_heart:
            best_shape, best_score = ranked_no_heart[0]

    best_shape = _apply_shape_tiebreakers(best_shape, shape_scores, ratios_raw)
    best_shape, _diamond_rule = _resolve_heart_diamond_winner(best_shape, shape_scores, ratios_raw)

    if best_shape != ranked[0][0]:
        best_score = shape_scores[best_shape]

    score_gap = round(best_score - (ranked[1][1] if len(ranked) > 1 else 0.0), 4)
    adjustment_debug["score_gap"] = score_gap

    return best_shape, best_score, shape_scores, ranked, adjustment_debug


# Apply override rules when a specific facial ratio signal is unmistakable.
def _apply_strong_signal_overrides(shape, confidence, shape_scores, ratios_raw):
    """Refine the scoring winner when one ratio pattern is unmistakable."""
    l2c = ratios_raw["length_to_cheek_ratio"]
    j2c = ratios_raw["jaw_to_cheek_ratio"]
    f2c = ratios_raw["forehead_to_cheek_ratio"]
    jfs = ratios_raw["jaw_forehead_similarity"]
    heart_score = shape_scores.get("heart", 0)

    if _heart_qualifies(ratios_raw) and heart_score >= 0.55:
        return "heart", max(confidence, heart_score), "heart_strict"

    if f2c <= 0.90 and j2c <= 0.82 and shape_scores.get("diamond", 0) >= 0.55:
        return "diamond", max(confidence, shape_scores["diamond"]), "diamond_narrow_forehead"
    if l2c >= 1.54 and shape_scores.get("rectangle", 0) >= 0.55:
        return "rectangle", max(confidence, shape_scores["rectangle"]), "rectangle_long_face"
    if l2c <= 1.16 and j2c >= 0.88 and shape_scores.get("round", 0) >= 0.50:
        return "round", max(confidence, shape_scores["round"]), "round_compact"
    if jfs >= 0.94 and 1.20 <= l2c <= 1.34 and j2c >= 0.90:
        return "square", max(confidence, shape_scores.get("square", confidence)), "square_angular_jaw"
    return shape, confidence, None


# Print face geometry details, ratios, and shape scoring information to terminal.
def _print_face_debug(
    measurements,
    ratios,
    shape,
    confidence,
    shape_scores,
    ranked,
    override_applied,
    alternative_shape,
    adjustment_debug,
):
    top3 = ranked[:3]
    second_shape = ranked[1][0] if len(ranked) > 1 else None

    print("\n=== Face Shape Detection Debug ===")
    print(f"Detected face shape: {shape}")
    print(f"Confidence: {confidence}")
    print(f"Winning shape: {shape}")
    print(f"Second-best shape: {second_shape}")
    print(f"Alternative shape: {alternative_shape}")
    print(f"Score gap: {adjustment_debug.get('score_gap')}")
    print(f"Round boost: {adjustment_debug.get('round_boost')}")
    print(f"Heart penalty: {adjustment_debug.get('heart_penalty')}")
    print(f"Diamond boost: {adjustment_debug.get('diamond_boost')}")
    print("Top 3 shape scores:")
    for name, score in top3:
        print(f"  {name}: {score}")
    print("Measurements (px):")
    for key in ("face_length", "cheekbone_width", "jaw_width", "forehead_width"):
        if key in measurements:
            print(f"  {key}: {measurements[key]}")
    for key, value in measurements.items():
        if key not in ("face_length", "cheekbone_width", "jaw_width", "forehead_width"):
            print(f"  {key}: {value}")
    print("Ratios:")
    for key in (
        "length_to_cheek_ratio",
        "jaw_to_cheek_ratio",
        "forehead_to_cheek_ratio",
        "jaw_to_forehead_ratio",
    ):
        if key in ratios:
            print(f"  {key}: {ratios[key]}")
    for key, value in ratios.items():
        if key not in (
            "length_to_cheek_ratio",
            "jaw_to_cheek_ratio",
            "forehead_to_cheek_ratio",
            "jaw_to_forehead_ratio",
        ):
            print(f"  {key}: {value}")
    print("All shape scores:")
    for key, value in ranked:
        print(f"  {key}: {value}")
    print(f"Override applied: {override_applied or 'none'}")
    print("=================================\n")


# Classify face shape from landmarks and compile detailed analysis metadata.
def _classify_face_shape(points, print_debug=True):
    """
    Classify face shape using weighted multi-ratio Gaussian scoring across all shapes.
    Returns (shape, analysis_dict) where analysis includes measurements, ratios,
    confidence, per-shape scores, and tie-break metadata.
    """
    geo, err = _measure_face_geometry(points)
    if err:
        return "unknown", {
            "error": err.get("error"),
            "measurements": {},
            "ratios": {},
            "confidence": 0.0,
            "shape_scores": {},
            "alternative_shape": None,
            "winning_shape": None,
            "second_best_shape": None,
            "top_3_shapes": [],
            "override_applied": None,
            "classification_method": "failed",
        }

    measurements = geo["measurements"]
    ratios = geo["ratios"]
    ratios_raw = geo["ratios_raw"]

    shape, confidence, shape_scores, ranked, adjustment_debug = _score_all_shapes(ratios_raw)
    pre_override_shape = shape
    shape, confidence, override_applied = _apply_strong_signal_overrides(
        shape, confidence, shape_scores, ratios_raw
    )
    if shape == "heart" and not _heart_qualifies(ratios_raw):
        ranked_no_heart = _rank_shape_scores(
            {k: v for k, v in shape_scores.items() if k != "heart"}
        )
        if ranked_no_heart:
            shape = ranked_no_heart[0][0]
            confidence = ranked_no_heart[0][1]
            override_applied = "heart_disqualified"
    confidence = round(min(1.0, max(0.0, confidence)), 4)

    ranked = _rank_shape_scores(shape_scores)
    winning_shape = shape
    second_best_shape = ranked[1][0] if len(ranked) > 1 else None
    if winning_shape == second_best_shape and len(ranked) > 2:
        second_best_shape = ranked[2][0]
    alternative_shape = second_best_shape
    top_3_shapes = [{"shape": name, "score": score} for name, score in ranked[:3]]
    score_gap = adjustment_debug.get("score_gap")
    if ranked:
        winner_score = shape_scores.get(winning_shape, confidence)
        runner_score = ranked[1][1] if len(ranked) > 1 else 0.0
        score_gap = round(winner_score - runner_score, 4)

    analysis = {
        "measurements": measurements,
        "ratios": ratios,
        "confidence": confidence,
        "shape_scores": shape_scores,
        "alternative_shape": alternative_shape,
        "winning_shape": winning_shape,
        "second_best_shape": second_best_shape,
        "top_3_shapes": top_3_shapes,
        "pre_override_shape": pre_override_shape,
        "override_applied": override_applied,
        "score_gap": score_gap,
        "round_boost": adjustment_debug.get("round_boost"),
        "heart_penalty": adjustment_debug.get("heart_penalty"),
        "diamond_boost": adjustment_debug.get("diamond_boost"),
        "classification_method": "weighted_multi_ratio_gaussian_scoring",
    }

    if print_debug:
        _print_face_debug(
            measurements,
            ratios,
            shape,
            confidence,
            shape_scores,
            ranked,
            override_applied,
            alternative_shape,
            {**adjustment_debug, "score_gap": score_gap},
        )
    logger.info(
        "face_shape=%s confidence=%s alternative=%s override=%s score_gap=%s "
        "round_boost=%s heart_penalty=%s diamond_boost=%s top3=%s",
        shape,
        confidence,
        alternative_shape,
        override_applied,
        score_gap,
        adjustment_debug.get("round_boost"),
        adjustment_debug.get("heart_penalty"),
        adjustment_debug.get("diamond_boost"),
        top_3_shapes,
    )

    return shape, analysis


# Convert MediaPipe face landmarks to normalized and pixel coordinates list.
def _extract_points_from_mesh(face_landmarks, img_w, img_h):
    points = []
    for idx, lm in enumerate(face_landmarks.landmark):
        x_px = int(lm.x * img_w)
        y_px = int(lm.y * img_h)
        points.append(
            {
                "id": idx,
                "x": x_px,
                "y": y_px,
                "x_norm": round(float(lm.x), 6),
                "y_norm": round(float(lm.y), 6),
                "z_norm": round(float(lm.z), 6),
            }
        )
    return points


# Simple endpoint to check the health status of the AI blueprint.
@ai_bp.route("/", methods=["GET"])
def ai_home():
    """Health/check route for AI module."""
    return jsonify({"message": "AI route working"}), 200


# Calculate the average X and Y coordinates for a set of landmark indices.
def _avg_xy(points, indices):
    xs = []
    ys = []
    for idx in indices:
        p = points.get(idx)
        if not p:
            continue
        xs.append(p["x"])
        ys.append(p["y"])
    if not xs:
        return None
    return {"x": sum(xs) / len(xs), "y": sum(ys) / len(ys)}


# Retrieve all jewelry catalog items from the database.
def _fetch_all_jewelry_items():
    conn = _get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """
        SELECT id, name, type, style, image, description, created_at
        FROM jewelry_items
        ORDER BY id DESC
        """
    )
    items = cursor.fetchall()
    cursor.close()
    conn.close()
    return items


# Preferred jewelry styles when keyword match is weak (shape-specific, not a global default).
SHAPE_STYLE_FALLBACK = {
    "round": ["drop", "dangle", "long", "angular"],
    "oval": ["stud", "hoop", "classic", "minimal"],
    "square": ["hoop", "round", "curved", "soft"],
    "heart": ["drop", "teardrop", "chandelier", "delicate"],
    "diamond": ["stud", "drop", "curved", "short"],
    "rectangle": ["hoop", "choker", "cluster", "wide"],
}


# Compute recommendation matching score for a jewelry item based on face shape.
def _score_jewelry_item(item, face_shape, keywords):
    """Score one jewelry item; style field matches weigh highest."""
    style_field = str(item.get("style") or "").lower().strip()
    name = str(item.get("name") or "").lower()
    item_type = str(item.get("type") or "").lower()
    description = str(item.get("description") or "").lower()

    score = 0
    matched_keywords = []
    matched_styles = set()

    for kw in keywords:
        if style_field == kw:
            score += STYLE_MATCH_POINTS
            matched_keywords.append(f"style:{kw}")
            matched_styles.add(kw)
        elif kw in name or kw in item_type or (kw in style_field and kw not in matched_styles):
            score += KEYWORD_MATCH_POINTS
            matched_keywords.append(kw)
        elif kw in description:
            score += DESCRIPTION_MATCH_POINTS
            matched_keywords.append(f"desc:{kw}")

    if score == 0:
        for fb in SHAPE_STYLE_FALLBACK.get(face_shape, []):
            if fb == style_field:
                score += STYLE_MATCH_POINTS
                matched_keywords.append(f"style:{fb}")
            elif fb in name or fb in item_type or fb in style_field:
                score += KEYWORD_MATCH_POINTS
                matched_keywords.append(fb)
            elif fb in description:
                score += DESCRIPTION_MATCH_POINTS
                matched_keywords.append(f"desc:{fb}")

    return score, matched_keywords


# Generate a unique key for matching similar duplicate jewelry items.
def _item_similarity_key(item):
    """Normalize item identity for near-duplicate detection."""
    name = str(item.get("name") or "").lower()
    style = str(item.get("style") or "").lower()
    item_type = str(item.get("type") or "").lower()
    return f"{item_type}|{style}|{name[:40]}"


# Pick diverse jewelry items to avoid near-duplicate recommendations.
def _pick_diverse_recommendations(scored_rows, limit):
    """
    Select top items while diversifying styles and avoiding near-duplicate pieces
    when scores are close.
    """
    if not scored_rows:
        return []

    sorted_rows = sorted(scored_rows, key=lambda row: (row[0], row[1].get("id", 0)), reverse=True)
    positive_rows = [row for row in sorted_rows if row[0] > 0]
    pool = positive_rows if positive_rows else sorted_rows

    if not pool:
        return []

    top_score = pool[0][0]
    score_band = max(8, int(top_score * 0.25)) if top_score > 0 else 0
    selected = []
    used_styles = {}
    used_types = {}
    used_keys = set()

    # Penalize duplicate types/styles to ensure recommendations stay diverse.
    def diversity_penalty(row):
        score, item, _matched = row
        style = str(item.get("style") or "unknown").lower()
        item_type = str(item.get("type") or "other").lower()
        sim_key = _item_similarity_key(item)
        penalty = 0
        if sim_key in used_keys:
            penalty += 50
        if used_styles.get(style, 0) >= 1 and (top_score - score) <= score_band:
            penalty += 12
        if used_types.get(item_type, 0) >= 2 and (top_score - score) <= score_band:
            penalty += 8
        return penalty

    remaining = list(pool)
    while remaining and len(selected) < limit:
        remaining.sort(
            key=lambda row: (row[0] - diversity_penalty(row), row[1].get("id", 0)),
            reverse=True,
        )
        best = remaining.pop(0)
        score, item, matched = best
        style = str(item.get("style") or "unknown").lower()
        item_type = str(item.get("type") or "other").lower()
        sim_key = _item_similarity_key(item)

        selected.append(best)
        used_keys.add(sim_key)
        used_styles[style] = used_styles.get(style, 0) + 1
        used_types[item_type] = used_types.get(item_type, 0) + 1

    return selected


# Format the selected recommendations into the final JSON list structure.
def _build_recommendation_items(scored_rows, limit):
    top_rows = _pick_diverse_recommendations(scored_rows, limit)
    recs = []
    for score, item, matched in top_rows:
        created = item.get("created_at")
        recs.append(
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "type": item.get("type"),
                "style": item.get("style"),
                "image": item.get("image") or "",
                "description": item.get("description") or "",
                "match_score": score,
                "matched_keywords": matched,
                "created_at": created.isoformat() if created else None,
            }
        )
    return recs


# Score and filter catalog jewelry items based on face shape styling rules.
def _score_recommendations(face_shape, limit):
    face_shape = _normalize_shape(face_shape)
    if face_shape not in FACE_SHAPE_RULES:
        return {
            "error": f"Cannot recommend: invalid face shape '{face_shape}'",
            "items": [],
            "strategy_keywords": [],
        }

    keywords = FACE_SHAPE_RULES[face_shape]
    try:
        items = _fetch_all_jewelry_items()
    except Exception as e:
        return {"error": str(e), "items": [], "strategy_keywords": keywords}

    scored = []
    for item in items:
        score, matched_keywords = _score_jewelry_item(item, face_shape, keywords)
        scored.append((score, item, matched_keywords))

    recs = _build_recommendation_items(scored, limit)
    return {"items": recs, "strategy_keywords": keywords}


# Format the final face shape classification and measurements response payload.
def _shape_analysis_response(analysis, face_shape):
    """Shared face-shape fields for API responses."""
    return {
        "face_shape": face_shape,
        "confidence": analysis.get("confidence", 0),
        "alternative_shape": analysis.get("alternative_shape"),
        "shape_scores": analysis.get("shape_scores") or {},
        "measurements": analysis.get("measurements") or {},
        "ratios": analysis.get("ratios") or {},
        "debug": {
            "winning_shape": analysis.get("winning_shape"),
            "second_best_shape": analysis.get("second_best_shape"),
            "top_3_shapes": analysis.get("top_3_shapes") or [],
            "override_applied": analysis.get("override_applied"),
            "pre_override_shape": analysis.get("pre_override_shape"),
            "classification_method": analysis.get("classification_method"),
            "score_gap": analysis.get("score_gap"),
            "round_boost": analysis.get("round_boost"),
            "heart_penalty": analysis.get("heart_penalty"),
            "diamond_boost": analysis.get("diamond_boost"),
        },
    }


# API endpoint to calculate stable neck and ear coordinates for virtual try-on.
@ai_bp.route("/tryon/anchors", methods=["POST"])
def tryon_anchors():
    """
    Compute stable jewelry anchors from face landmarks.

    Expected JSON:
      {
        "imageWidth": 1280,
        "imageHeight": 720,
        "landmarks": [{"x": 0.12, "y": 0.34, "z": -0.01}, ...]
      }

    Returns:
      {
        "anchors": {
          "leftEar": { "x": 123, "y": 210 },
          "rightEar": { "x": 456, "y": 208 },
          "neckCenter": { "x": 300, "y": 520 }
        },
        "sizes": { "earringRadius": 18, "necklaceRadius": 220 }
      }
    """
    payload = request.get_json(silent=True) or {}
    landmarks = payload.get("landmarks") or []
    w = payload.get("imageWidth")
    h = payload.get("imageHeight")

    try:
        w = int(w)
        h = int(h)
    except (TypeError, ValueError):
        record_metric("tryon", "tn")
        return jsonify({"message": "imageWidth and imageHeight must be integers"}), 400

    if w <= 0 or h <= 0:
        record_metric("tryon", "tn")
        return jsonify({"message": "imageWidth and imageHeight must be positive"}), 400

    if not isinstance(landmarks, list) or len(landmarks) < 200:
        record_metric("tryon", "tn")
        return jsonify({"message": "landmarks must be a list of face points"}), 400

    # Build an index->point dict in pixel coordinates.
    pts = {}
    for i, lm in enumerate(landmarks):
        if not isinstance(lm, dict):
            continue
        x = lm.get("x")
        y = lm.get("y")
        if x is None or y is None:
            continue
        try:
            x = float(x)
            y = float(y)
        except (TypeError, ValueError):
            continue
        # Accept either normalized (0..1) or pixel.
        if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            x_px = x * w
            y_px = y * h
        else:
            x_px = x
            y_px = y
        pts[i] = {"x": float(x_px), "y": float(y_px)}

    # Face mesh / Face Landmarker indices (468 base topology; first 468 of 478 match).
    # - Cheeks/temples: 234+127 (L), 454+356 (R)
    # - Chin: 152
    # - Lower jaw corners: 172 (L), 397 (R) — stabilizes horizontal necklace placement vs. shoulders
    left_ear = _avg_xy(pts, [234, 127])
    right_ear = _avg_xy(pts, [454, 356])
    chin = pts.get(152)
    jaw_l = pts.get(172)
    jaw_r = pts.get(397)

    if not left_ear or not right_ear or not chin:
        record_metric("tryon", "fn")
        return jsonify({"message": "Missing required landmark indices for anchors"}), 400

    ear_dx = right_ear["x"] - left_ear["x"]
    ear_dy = right_ear["y"] - left_ear["y"]
    ear_dist = (ear_dx * ear_dx + ear_dy * ear_dy) ** 0.5

    # Jaw span approximates "shoulder line" width at face bottom — scales necklace width & drop.
    if jaw_l and jaw_r:
        jaw_width = dist((jaw_l["x"], jaw_l["y"]), (jaw_r["x"], jaw_r["y"]))
        jaw_mid_x = (jaw_l["x"] + jaw_r["x"]) / 2.0
    else:
        jaw_width = ear_dist * 0.88
        jaw_mid_x = chin["x"]

    # Blend chin x toward jaw midpoint so the V-neck sits on the chest, not the chin tip.
    neck_x = chin["x"] * 0.42 + jaw_mid_x * 0.58
    # Drop below chin: ear span + jaw width proxy (wider lower face → slightly lower drape).
    neck_drop = max(20.0, 0.15 * ear_dist + 0.05 * jaw_width)
    neck_center = {"x": neck_x, "y": chin["y"] + neck_drop}

    # Suggested sizes in pixels (necklace arc fallback; front-end scales PNG separately).
    earring_radius = max(6.0, 0.045 * ear_dist)
    necklace_radius = max(40.0, 0.52 * ear_dist + 0.08 * jaw_width)

    # Track Try-On stability for each frame anchors request
    record_tryon_frame(
        neck_center["x"], neck_center["y"],
        w=w, h=h,
        chin=chin,
        left_ear=left_ear,
        right_ear=right_ear
    )

    return (
        jsonify(
            {
                "anchors": {
                    "leftEar": left_ear,
                    "rightEar": right_ear,
                    "neckCenter": neck_center,
                },
                "sizes": {
                    "earringRadius": earring_radius,
                    "necklaceRadius": necklace_radius,
                },
                "debug": {
                    "earDistance": ear_dist,
                    "imageWidth": w,
                    "imageHeight": h,
                },
            }
        ),
        200,
    )


# API endpoint that analyzes face geometry to recommend matching jewelry.
@ai_bp.route("/tryon/recommendations", methods=["POST"])
def tryon_recommendations():
    """
    Recommend jewelry using face landmarks -> face shape -> keyword scoring.

    Expected JSON:
      {
        "imageWidth": 1280,
        "imageHeight": 720,
        "landmarks": [{"x": 0.12, "y": 0.34, "z": -0.01}, ...],
        "limit": 8
      }
    """
    payload = request.get_json(silent=True) or {}
    landmarks = payload.get("landmarks") or []
    w = payload.get("imageWidth")
    h = payload.get("imageHeight")
    limit = payload.get("limit", 8)

    try:
        w = int(w)
        h = int(h)
    except (TypeError, ValueError):
        return jsonify({"message": "imageWidth and imageHeight must be integers"}), 400

    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 8
    limit = max(1, min(limit, 20))

    if w <= 0 or h <= 0:
        return jsonify({"message": "imageWidth and imageHeight must be positive"}), 400

    if not isinstance(landmarks, list) or len(landmarks) < 200:
        return jsonify({"message": "landmarks must be a list of face points"}), 400

    # Map landmark index -> pixel coords (must keep indices; do not append-only).
    point_map = {}
    for idx, lm in enumerate(landmarks):
        if not isinstance(lm, dict):
            continue
        x = lm.get("x")
        y = lm.get("y")
        if x is None or y is None:
            continue
        try:
            x = float(x)
            y = float(y)
        except (TypeError, ValueError):
            continue
        if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            x_px = x * w
            y_px = y * h
        else:
            x_px = x
            y_px = y
        point_map[idx] = {"x": float(x_px), "y": float(y_px)}

    if len(point_map) < 200:
        record_metric("face_detect", "tn")
        return jsonify({"message": "Not enough valid landmark points"}), 400

    face_shape, analysis = _classify_face_shape(point_map)
    shape_payload = _shape_analysis_response(analysis, face_shape)
    if face_shape == "unknown":
        record_metric("face_detect", "fp")
        return (
            jsonify(
                {
                    "message": "Could not classify face shape from landmarks",
                    **shape_payload,
                    "debug": {
                        **(shape_payload.get("debug") or {}),
                        "error": analysis.get("error"),
                    },
                }
            ),
            422,
        )

    confidence = analysis.get("confidence", 0)
    update_face_confidence(confidence)
    if confidence >= 0.70:
        record_metric("face_detect", "tp")
    else:
        record_metric("face_detect", "fp")

    scored = _score_recommendations(face_shape, limit)
    recommendations = scored.get("items", [])
    record_recommendations_list(recommendations, is_error=bool(scored.get("error")))
    if scored.get("error"):
        return (
            jsonify({"message": "Failed to fetch jewelry items", "error": scored["error"]}),
            500,
        )

    return (
        jsonify(
            {
                "message": "Recommendations generated",
                **shape_payload,
                "strategy_keywords": scored.get("strategy_keywords") or [],
                "count": len(scored["items"]),
                "recommendations": scored["items"],
            }
        ),
        200,
    )


# API endpoint to detect and return face landmarks using MediaPipe.
@ai_bp.route("/face-detect", methods=["POST"])
def face_detect():
    """Detect face landmarks with MediaPipe and return processed image URL."""
    try:
        import cv2
        import mediapipe as mp
        import numpy as np
    except Exception as import_error:
        return _ai_import_error_response(import_error)

    if "file" not in request.files:
        return jsonify({"message": "Missing file field 'file'"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"message": "No file selected"}), 400
    if not _allowed_file(file.filename):
        return jsonify({"message": "Invalid image type. Use png/jpg/jpeg/webp"}), 400

    file_bytes = np.frombuffer(file.read(), np.uint8)
    image_bgr = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    if image_bgr is None:
        return jsonify({"message": "Could not read image"}), 400

    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    img_h, img_w = image_bgr.shape[:2]

    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
    ) as face_mesh:
        results = face_mesh.process(image_rgb)

    if not results.multi_face_landmarks:
        return jsonify({"message": "No face detected"}), 404

    face_landmarks = results.multi_face_landmarks[0]
    points = []
    for idx, lm in enumerate(face_landmarks.landmark):
        x_px = int(lm.x * img_w)
        y_px = int(lm.y * img_h)
        points.append(
            {
                "id": idx,
                "x": x_px,
                "y": y_px,
                "x_norm": round(float(lm.x), 6),
                "y_norm": round(float(lm.y), 6),
                "z_norm": round(float(lm.z), 6),
            }
        )
        cv2.circle(image_bgr, (x_px, y_px), 1, (0, 255, 0), -1)

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    saved_name = f"face_landmarks_{uuid.uuid4().hex}.jpg"
    cv2.imwrite(os.path.join(upload_dir, saved_name), image_bgr)
    processed_url = f"{request.host_url.rstrip('/')}/uploads/{saved_name}"

    return (
        jsonify(
            {
                "message": "Face landmarks detected successfully",
                "landmark_count": len(points),
                "landmarks": points,
                "processed_image_url": processed_url,
            }
        ),
        200,
    )


# API endpoint to classify face shape and recommend styling items.
@ai_bp.route("/face-shape", methods=["POST"])
def face_shape():
    """Detect face landmarks and classify face shape using landmark ratios."""
    try:
        import cv2
        import mediapipe as mp
        import numpy as np
    except Exception as import_error:
        record_metric("face_detect", "fn")
        return _ai_import_error_response(import_error)

    if "file" not in request.files:
        record_metric("face_detect", "tn")
        return jsonify({"message": "Missing file field 'file'"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        record_metric("face_detect", "tn")
        return jsonify({"message": "No file selected"}), 400
    if not _allowed_file(file.filename):
        record_metric("face_detect", "tn")
        return jsonify({"message": "Invalid image type. Use png/jpg/jpeg/webp"}), 400

    file_bytes = np.frombuffer(file.read(), np.uint8)
    image_bgr = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    if image_bgr is None:
        record_metric("face_detect", "fp")
        return jsonify({"message": "Could not read image"}), 400

    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    img_h, img_w = image_bgr.shape[:2]

    # Two-pass classification for stability:
    # 1) original RGB, 2) contrast-enhanced RGB.
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    gray_eq = clahe.apply(gray)
    image_eq_rgb = cv2.cvtColor(gray_eq, cv2.COLOR_GRAY2RGB)

    candidates = []
    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.55,
    ) as face_mesh:
        for variant_name, variant_img in (
            ("original", image_rgb),
            ("contrast_enhanced", image_eq_rgb),
        ):
            results = face_mesh.process(variant_img)
            if not results.multi_face_landmarks:
                continue
            face_landmarks = results.multi_face_landmarks[0]
            pts = _extract_points_from_mesh(face_landmarks, img_w, img_h)
            compact_pts = [{"id": p["id"], "x": p["x"], "y": p["y"]} for p in pts]
            shape, analysis = _classify_face_shape(compact_pts, print_debug=False)
            confidence = analysis.get("confidence", 0)
            candidates.append(
                {
                    "variant": variant_name,
                    "points": pts,
                    "shape": shape,
                    "analysis": analysis,
                    "confidence": confidence,
                }
            )

    if not candidates:
        record_metric("face_detect", "fn")
        return jsonify({"message": "No face detected"}), 404

    # Prefer candidate with higher confidence; skip unknown classifications when possible.
    valid = [c for c in candidates if c["shape"] != "unknown"]
    pool = valid if valid else candidates
    best = sorted(pool, key=lambda c: c["confidence"], reverse=True)[0]
    predicted_shape = best["shape"]
    analysis = best["analysis"]
    points = best["points"]
    shape_payload = _shape_analysis_response(analysis, predicted_shape)

    # Print the debug info only for the selected winning candidate variant
    _print_face_debug(
        analysis["measurements"],
        analysis["ratios"],
        predicted_shape,
        best["confidence"],
        analysis["shape_scores"],
        _rank_shape_scores(analysis["shape_scores"]),
        analysis["override_applied"],
        analysis["alternative_shape"],
        analysis
    )

    if predicted_shape == "unknown":
        record_metric("face_detect", "fp")
        return (
            jsonify(
                {
                    "message": "Face detected but shape could not be classified",
                    **shape_payload,
                    "debug": {
                        **(shape_payload.get("debug") or {}),
                        "error": analysis.get("error"),
                        "variant_used": best["variant"],
                    },
                }
            ),
            422,
        )

    # Face classification quality check
    # High confidence (>=0.70) counts as True Positive, lower confidence counts as False Positive (ambiguous classification)
    best_confidence = best["confidence"]
    update_face_confidence(best_confidence)
    if best_confidence >= 0.70:
        record_metric("face_detect", "tp")
    else:
        record_metric("face_detect", "fp")

    for p in points:
        cv2.circle(image_bgr, (int(p["x"]), int(p["y"])), 1, (0, 255, 0), -1)

    scored = _score_recommendations(predicted_shape, 12)
    recommendations = scored.get("items", [])
    record_recommendations_list(recommendations, is_error=bool(scored.get("error")))

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    saved_name = f"face_shape_{uuid.uuid4().hex}.jpg"
    cv2.imwrite(os.path.join(upload_dir, saved_name), image_bgr)
    processed_url = f"{request.host_url.rstrip('/')}/uploads/{saved_name}"

    return (
        jsonify(
            {
                "message": "Face shape predicted successfully",
                **shape_payload,
                "debug": {
                    **(shape_payload.get("debug") or {}),
                    "variant_used": best["variant"],
                },
                "landmark_count": len(points),
                "processed_image_url": processed_url,
                "recommendations": recommendations,
                "strategy_keywords": scored.get("strategy_keywords") or [],
            }
        ),
        200,
    )


# Placeholder API route for performing the virtual try-on overlay.
@ai_bp.route("/virtual-tryon", methods=["POST"])
def virtual_tryon():
    """Placeholder route for virtual try-on."""
    payload = request.get_json(silent=True) or {}
    return jsonify(
        {
            "message": "Virtual try-on placeholder",
            "input": payload,
            "result": {"preview_url": "https://example.com/preview.png"},
        }
    ), 200


# API endpoint to request styling suggestions directly by face shape name.
@ai_bp.route("/recommendations", methods=["POST"])
def recommend_by_face_shape():
    """
    Recommend jewelry by face shape using simple keyword matching.
    Request JSON:
      {
        "face_shape": "round",
        "limit": 6
      }
    """
    payload = request.get_json(silent=True) or {}
    face_shape = _normalize_shape(payload.get("face_shape"))
    limit = payload.get("limit", 6)

    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 6
    limit = max(1, min(limit, 20))

    if face_shape not in FACE_SHAPE_RULES:
        record_metric("recommendation", "tn")
        return (
            jsonify(
                {
                    "message": "Invalid or missing face_shape",
                    "allowed_face_shapes": list(FACE_SHAPE_RULES.keys()),
                }
            ),
            400,
        )

    scored = _score_recommendations(face_shape, limit)
    recommendations = scored.get("items", [])
    record_recommendations_list(recommendations, is_error=bool(scored.get("error")))
    if scored.get("error"):
        return jsonify({"message": "Failed to fetch jewelry items", "error": scored["error"]}), 500

    return (
        jsonify(
            {
                "message": "Recommendations generated",
                "face_shape": face_shape,
                "confidence": None,
                "alternative_shape": None,
                "shape_scores": {},
                "strategy_keywords": scored.get("strategy_keywords") or [],
                "count": len(scored["items"]),
                "recommendations": scored["items"],
            }
        ),
        200,
    )
