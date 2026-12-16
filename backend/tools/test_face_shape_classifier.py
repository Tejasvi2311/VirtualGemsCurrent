"""
Synthetic face-shape classifier test utility.

Run from the backend directory:
  python tools/test_face_shape_classifier.py

Verifies that each canonical face shape is detected without collapsing
into a single category (especially Heart).
"""

import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from routes.ai import (  # noqa: E402
    SHAPE_PROFILES,
    _classify_face_shape,
    _rank_shape_scores,
)


def build_synthetic_landmarks(
    length_to_cheek,
    jaw_to_cheek,
    forehead_to_cheek,
    chin_to_jaw=0.72,
    jawline_angularity=0.05,
    base_cheek_width=220,
    cx=500,
    cy=420,
):
    """Build a minimal landmark map with target facial ratios."""
    cheekbone_width = base_cheek_width
    face_length = length_to_cheek * cheekbone_width
    jaw_width = jaw_to_cheek * cheekbone_width
    forehead_width = forehead_to_cheek * cheekbone_width
    chin_width = chin_to_jaw * jaw_width
    jaw_y = cy + jawline_angularity * cheekbone_width

    return {
        10: {"x": cx, "y": cy - face_length * 0.48},
        152: {"x": cx, "y": cy + face_length * 0.52},
        234: {"x": cx - cheekbone_width / 2, "y": cy},
        454: {"x": cx + cheekbone_width / 2, "y": cy},
        172: {"x": cx - jaw_width / 2, "y": jaw_y},
        397: {"x": cx + jaw_width / 2, "y": jaw_y},
        127: {"x": cx - forehead_width / 2, "y": cy - cheekbone_width * 0.10},
        356: {"x": cx + forehead_width / 2, "y": cy - cheekbone_width * 0.10},
        149: {"x": cx - chin_width / 2, "y": cy + face_length * 0.34},
        378: {"x": cx + chin_width / 2, "y": cy + face_length * 0.34},
    }


def _profile_targets(shape):
    profile = SHAPE_PROFILES[shape]
    return {
        "length_to_cheek": profile["length_to_cheek_ratio"][0],
        "jaw_to_cheek": profile["jaw_to_cheek_ratio"][0],
        "forehead_to_cheek": profile["forehead_to_cheek_ratio"][0],
        "chin_to_jaw": profile.get("chin_to_jaw_ratio", (0.72, 0.08))[0],
        "jawline_angularity": profile.get("jawline_angularity", (0.05, 0.04))[0],
    }


TEST_CASES = [
    ("round", _profile_targets("round")),
    ("oval", _profile_targets("oval")),
    ("square", _profile_targets("square")),
    ("heart", _profile_targets("heart")),
    ("diamond", _profile_targets("diamond")),
    ("rectangle", _profile_targets("rectangle")),
]

# Typical real-world ratios that previously collapsed to Heart (narrow jaw, normal forehead).
ANTI_HEART_REGRESSION = {
    "label": "anti_heart_regression",
    "expected_not": "heart",
    "params": {
        "length_to_cheek": 1.12,
        "jaw_to_cheek": 0.78,
        "forehead_to_cheek": 0.96,
        "chin_to_jaw": 0.75,
        "jawline_angularity": 0.05,
    },
}


def run_tests():
    print("=" * 72)
    print("VirtualGems Face Shape Classifier — Synthetic Test Run")
    print("=" * 72)

    results = []
    for expected_shape, ratios in TEST_CASES:
        points = build_synthetic_landmarks(
            length_to_cheek=ratios["length_to_cheek"],
            jaw_to_cheek=ratios["jaw_to_cheek"],
            forehead_to_cheek=ratios["forehead_to_cheek"],
            chin_to_jaw=ratios["chin_to_jaw"],
            jawline_angularity=ratios["jawline_angularity"],
        )
        predicted, analysis = _classify_face_shape(points)
        ranked = _rank_shape_scores(analysis.get("shape_scores") or {})
        top3 = ranked[:3]

        ok = predicted == expected_shape
        results.append((expected_shape, predicted, ok))

        print(f"\n--- Expected: {expected_shape.upper()} ---")
        print(f"Predicted: {predicted}  |  Match: {'PASS' if ok else 'FAIL'}")
        print(f"Confidence: {analysis.get('confidence')}")
        print(f"Alternative: {analysis.get('alternative_shape')}")
        print(f"Override: {analysis.get('override_applied') or 'none'}")
        print(f"Heart penalty: {analysis.get('heart_penalty')}  Round boost: {analysis.get('round_boost')}")
        print("Top 3 scores:")
        for name, score in top3:
            marker = " <--" if name == predicted else ""
            print(f"  {name}: {score}{marker}")
        print("Input ratios:")
        measured = analysis.get("ratios") or {}
        for key in (
            "length_to_cheek_ratio",
            "jaw_to_cheek_ratio",
            "forehead_to_cheek_ratio",
            "jaw_to_forehead_ratio",
        ):
            print(f"  {key}: {measured.get(key)}")

    # Regression: narrow jaw alone must NOT produce Heart.
    reg = ANTI_HEART_REGRESSION
    reg_points = build_synthetic_landmarks(**reg["params"])
    reg_predicted, reg_analysis = _classify_face_shape(reg_points)
    reg_ok = reg_predicted != reg["expected_not"]
    results.append((reg["label"], reg_predicted, reg_ok))
    print(f"\n--- Regression: must NOT be Heart ---")
    print(f"Predicted: {reg_predicted}  |  Heart penalty: {reg_analysis.get('heart_penalty')}")
    print(f"Match: {'PASS' if reg_ok else 'FAIL'}")

    print("\n" + "=" * 72)
    print("SUMMARY")
    print("=" * 72)
    unique_predictions = {pred for _exp, pred, _ok in results}
    for expected, predicted, ok in results:
        status = "PASS" if ok else "FAIL"
        print(f"  {expected:10s} -> {predicted:10s}  [{status}]")

    passed = sum(1 for _e, _p, ok in results if ok)
    print(f"\nPassed: {passed}/{len(results)}")
    print(f"Unique predictions: {len(unique_predictions)} ({', '.join(sorted(unique_predictions))})")

    if len(unique_predictions) < 4:
        print("\nWARNING: Classifier may be collapsing toward too few categories.")
        return 1
    if passed < 4:
        print("\nWARNING: Fewer than 4/6 shapes matched exactly — review SHAPE_PROFILES.")
        return 1

    print("\nClassifier spread looks healthy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_tests())
