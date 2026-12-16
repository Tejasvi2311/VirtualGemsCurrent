import math
import os
import re
import threading
import time
import cv2
import numpy as np

_lock = threading.Lock()

# Global metrics state for legacy compatibility
METRICS = {
    "customization": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
    "database": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
    "face_detect": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
    "tryon": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
    "recommendation": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
}

# New performance metrics state
NEW_METRICS = {
    "recommendation": {
        "correct": 0,
        "total": 0
    },
    "customization": {
        "successful": 0,
        "total": 0
    },
    "tryon": {
        "correctly_aligned": 0,
        "total": 0
    }
}

# Store last TF-IDF calculation data
LAST_TFIDF_DATA = {
    "user_prompt": "No customization prompt processed yet.",
    "api_prompt": "No API prompt processed yet.",
    "terms": []
}

LATEST_FACE_CONFIDENCE = 0.0


def reset_metrics():
    """
    Resets the session state and global metrics dictionary back to 0.
    """
    global LATEST_FACE_CONFIDENCE, METRICS, NEW_METRICS, LAST_TFIDF_DATA
    with _lock:
        LATEST_FACE_CONFIDENCE = 0.0
        for feature in METRICS:
            METRICS[feature]["tp"] = 0
            METRICS[feature]["tn"] = 0
            METRICS[feature]["fp"] = 0
            METRICS[feature]["fn"] = 0
            
        NEW_METRICS["recommendation"]["correct"] = 0
        NEW_METRICS["recommendation"]["total"] = 0
        NEW_METRICS["customization"]["successful"] = 0
        NEW_METRICS["customization"]["total"] = 0
        NEW_METRICS["tryon"]["correctly_aligned"] = 0
        NEW_METRICS["tryon"]["total"] = 0
        
        LAST_TFIDF_DATA["user_prompt"] = "No customization prompt processed yet."
        LAST_TFIDF_DATA["api_prompt"] = "No API prompt processed yet."
        LAST_TFIDF_DATA["terms"] = []


def record_metric(feature, metric_type):
    """
    Legacy metric recorder. Updates legacy METRICS dict and also maps to new metrics if applicable,
    to maintain full backward compatibility.
    """
    global METRICS, NEW_METRICS
    with _lock:
        if feature in METRICS and metric_type in ["tp", "tn", "fp", "fn"]:
            METRICS[feature][metric_type] += 1
            
            # Map legacy customization calls if they happen
            if feature == "customization":
                NEW_METRICS["customization"]["total"] += 1
                if metric_type == "tp":
                    NEW_METRICS["customization"]["successful"] += 1
            # Map legacy recommendation calls if they happen
            elif feature == "recommendation":
                NEW_METRICS["recommendation"]["total"] += 1
                if metric_type == "tp":
                    NEW_METRICS["recommendation"]["correct"] += 1
            # Map legacy tryon calls if they happen
            elif feature == "tryon":
                NEW_METRICS["tryon"]["total"] += 1
                if metric_type == "tp":
                    NEW_METRICS["tryon"]["correctly_aligned"] += 1
                    
    print_terminal_report()


def is_image_empty(image_path):
    """
    Check if the image is empty (cannot be loaded, 0 size, or standard deviation < 1.0).
    """
    try:
        img = cv2.imread(image_path)
        if img is None or img.size == 0:
            return True
        if np.std(img) < 1.0:
            return True
        return False
    except Exception:
        return True


def is_image_blurry(image_path):
    """
    Check if the image is blurry using the Laplacian variance method.
    Threshold: variance < 50.0 is considered blurry.
    """
    try:
        img = cv2.imread(image_path)
        if img is None:
            return True
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        variance = cv2.Laplacian(gray, cv2.CV_64F).var()
        return variance < 50.0
    except Exception:
        return True





def is_prompt_irrelevant(prompt):
    """
    Check if the prompt is irrelevant to jewelry customization.
    """
    if not prompt:
        return True
    
    keywords = [
        "jewelry", "ring", "necklace", "earring", "gold", "silver", "diamond", "gem", 
        "bracelet", "pendant", "tiara", "stone", "bead", "metal", "emerald", "ruby", 
        "sapphire", "pearl", "platinum", "copper", "bronze", "wear", "ornament", "chain", 
        "stud", "hoop", "choker", "carat", "add", "change", "remove", "color", "make", 
        "bright", "clean", "shine", "edit", "replace", "modify", "custom", "background", "white"
    ]
    
    prompt_lower = prompt.lower()
    return not any(kw in prompt_lower for kw in keywords)


def validate_jewelry_image(image_path):
    """
    Validates if the image is a valid standalone jewelry image for editing.
    Checks: empty, blurry, noisy, and irrelevant (portrait or complex background).
    Returns (is_valid, error_type, message).
    """
    if not image_path or not os.path.exists(image_path):
        return False, "empty", "Invalid image: file missing or empty"
        
    try:
        img = cv2.imread(image_path)
        if img is None or img.size == 0:
            return False, "empty", "Invalid image: empty or cannot be read"
            
        # 1. Empty Check (solid color / no contrast)
        if np.std(img) < 1.0:
            return False, "empty", "Invalid image: empty or solid color"
            
        # 2. Blurry Check
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        blur_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        if blur_var < 50.0:
            return False, "blurry", "Invalid image: image is too blurry"

            
        # 4. Irrelevant Check (Contains a Face / Portrait Image)
        cascade_path = os.path.join(cv2.data.haarcascades, 'haarcascade_frontalface_default.xml')
        if os.path.exists(cascade_path):
            face_cascade = cv2.CascadeClassifier(cascade_path)
            faces = face_cascade.detectMultiScale(gray, 1.1, 4)
            if len(faces) > 0:
                return False, "irrelevant", "Invalid image: irrelevant (contains a face)"
                
        # 5. Irrelevant Check (Busy/complex background)
        h, w = img.shape[:2]
        borders = [img[0, :, :], img[-1, :, :], img[:, 0, :], img[:, -1, :]]
        border_pixels = np.concatenate([b.flatten() for b in borders])
        border_std = np.std(border_pixels)
        if border_std > 50.0:
            return False, "irrelevant", "Invalid image: irrelevant (busy/complex background)"
            
        return True, None, "Valid jewelry image"
    except Exception as e:
        return False, "empty", f"Invalid image: error validating ({str(e)})"


def record_customization_request(image_path, prompt, edited_image_url):
    """
    Increments customization request total, evaluates success based on rules:
    Unsuccessful if ref image is blurry/empty/noisy/irrelevant or edited_image_url is None.
    """
    global NEW_METRICS
    with _lock:
        NEW_METRICS["customization"]["total"] += 1
        
        is_successful = True
        
        if not image_path or not os.path.exists(image_path):
            is_successful = False
        else:
            is_valid, _, _ = validate_jewelry_image(image_path)
            if not is_valid:
                is_successful = False
            elif is_prompt_irrelevant(prompt):
                is_successful = False
            elif not edited_image_url:
                is_successful = False
                
        if is_successful:
            NEW_METRICS["customization"]["successful"] += 1
            
    print_terminal_report()


def record_tryon_frame(x, y, w=None, h=None, chin=None, left_ear=None, right_ear=None):
    """
    Increments tryon images total, evaluates correctness of alignment:
    Correct if jewelry fits perfectly around neck. Checks asymmetry and tilt.
    """
    global NEW_METRICS
    with _lock:
        NEW_METRICS["tryon"]["total"] += 1
        
        is_aligned = True
        
        # Check alignment using landmarks if available
        if chin and left_ear and right_ear and w and h:
            chin_y = chin.get("y", 0)
            left_x = left_ear.get("x", 0)
            right_x = right_ear.get("x", 0)
            
            # Ear distance
            ear_dist = math.sqrt((right_x - left_x)**2 + (right_ear.get("y", 0) - left_ear.get("y", 0))**2)
            
            # Neck center y must be below chin y
            if y <= chin_y:
                is_aligned = False
                
            # Neck center x must be within ears range with a small tolerance
            min_x = min(left_x, right_x)
            max_x = max(left_x, right_x)
            tol = 0.15 * ear_dist
            if not (min_x - tol <= x <= max_x + tol):
                is_aligned = False
                
            # Neck center y must not be too far below chin
            if (y - chin_y) > 0.65 * ear_dist:
                is_aligned = False
                
            # Must be within image bounds
            if not (0 <= x <= w and 0 <= y <= h):
                is_aligned = False
                
            # Asymmetry check (head turned sideways / profile view)
            d_left = math.sqrt((left_x - chin.get("x", 0))**2 + (left_ear.get("y", 0) - chin_y)**2)
            d_right = math.sqrt((right_x - chin.get("x", 0))**2 + (right_ear.get("y", 0) - chin_y)**2)
            if d_right > 0 and d_left > 0:
                ratio = d_left / d_right
                if ratio < 0.75 or ratio > 1.33:
                    is_aligned = False
                    
            # Tilt / Roll check (head rolled too far)
            dy_ears = abs(right_ear.get("y", 0) - left_ear.get("y", 0))
            if dy_ears > 0.22 * ear_dist:
                is_aligned = False
                
            # Size check: if the head is too far or too close
            if not (0.05 * w <= ear_dist <= 0.5 * w):
                is_aligned = False
        else:
            # Fallback checks if landmarks are not available
            if w and h:
                if not (0 <= x <= w and 0.1 * h <= y <= h):
                    is_aligned = False
            else:
                if x <= 0 or y <= 0:
                    is_aligned = False
                    
        if is_aligned:
            NEW_METRICS["tryon"]["correctly_aligned"] += 1
            
    print_terminal_report()


def record_recommendations_list(recommendations, is_error=False):
    """
    Record recommendation metric accuracy based on top 12 items.
    Items with match_score >= 15 are correct recommendations.
    """
    global NEW_METRICS
    if is_error or not recommendations:
        print_terminal_report()
        return

    with _lock:
        for item in recommendations[:12]:
            NEW_METRICS["recommendation"]["total"] += 1
            if item.get("match_score", 0) >= 15:
                NEW_METRICS["recommendation"]["correct"] += 1

    print_terminal_report()


def calculate_tfidf(user_prompt, api_prompt):
    """
    Calculates TF-IDF scores for the User Prompt and the API Prompt using pure Python
    and saves them to LAST_TFIDF_DATA, then prints both tables in the terminal.
    """
    def tokenize(text):
        text = text.lower()
        words = re.findall(r"\b[a-z]{2,15}\b", text)
        return words

    doc1 = tokenize(user_prompt)
    doc2 = tokenize(api_prompt)
    documents = [doc1, doc2]
    
    unique_words = sorted(list(set(doc1 + doc2)))

    # TF
    tf1 = {}
    total1 = len(doc1) if len(doc1) > 0 else 1
    for w in unique_words:
        tf1[w] = doc1.count(w) / total1

    tf2 = {}
    total2 = len(doc2) if len(doc2) > 0 else 1
    for w in unique_words:
        tf2[w] = doc2.count(w) / total2

    # IDF
    idf = {}
    N = len(documents)
    for w in unique_words:
        df = sum(1 for doc in documents if w in doc)
        idf[w] = math.log((1 + N) / (1 + df)) + 1.0

    # TF-IDF
    terms_list = []
    for w in unique_words:
        val1 = tf1[w] * idf[w]
        val2 = tf2[w] * idf[w]
        terms_list.append({
            "word": w,
            "user_tfidf": val1,
            "api_tfidf": val2,
            "idf": idf[w]
        })
        
    with _lock:
        LAST_TFIDF_DATA["user_prompt"] = user_prompt
        LAST_TFIDF_DATA["api_prompt"] = api_prompt
        LAST_TFIDF_DATA["terms"] = terms_list

    print_terminal_report()


def update_face_confidence(val):
    global LATEST_FACE_CONFIDENCE
    with _lock:
        LATEST_FACE_CONFIDENCE = float(val)


def print_terminal_report():
    """
    Formats and prints a simple, clean, plain text report on the console.
    No emojis. Displays TF-IDF table above the System Performance Metrics table.
    """
    with _lock:
        # 1. Print TF-IDF Table
        user_prompt = LAST_TFIDF_DATA.get("user_prompt", "")
        api_prompt = LAST_TFIDF_DATA.get("api_prompt", "")
        terms = LAST_TFIDF_DATA.get("terms", [])
        
        print("\n" + "=" * 90)
        print("TF-IDF SCORE ANALYSIS FOR JEWELRY CUSTOMIZATION PROMPTS")
        print("=" * 90)
        print(f"User Prompt: {user_prompt}")
        print(f"API Prompt: {api_prompt}")
        print("-" * 90)
        print(f"{'Word':<20} | {'User TF-IDF':<15} | {'API TF-IDF':<15} | {'IDF':<15}")
        print("-" * 90)
        if not terms:
            print(f"{'No prompt data processed yet':<90}")
        else:
            for t in terms:
                print(f"{t['word']:<20} | {t['user_tfidf']:<15.4f} | {t['api_tfidf']:<15.4f} | {t['idf']:<15.4f}")
        print("-" * 90)
        
        # 2. Calculate scores for performance metrics
        rec_correct = NEW_METRICS["recommendation"]["correct"]
        rec_total = NEW_METRICS["recommendation"]["total"]
        rec_score = (rec_correct / rec_total) * 100 if rec_total > 0 else 0.0
        
        cust_success = NEW_METRICS["customization"]["successful"]
        cust_total = NEW_METRICS["customization"]["total"]
        cust_score = (cust_success / cust_total) * 100 if cust_total > 0 else 0.0
        
        tryon_correct = NEW_METRICS["tryon"]["correctly_aligned"]
        tryon_total = NEW_METRICS["tryon"]["total"]
        tryon_score = (tryon_correct / tryon_total) * 100 if tryon_total > 0 else 0.0
        
        print("\n" + "=" * 90)
        print("SYSTEM PERFORMANCE METRICS REPORT")
        print("=" * 90)
        print(f"{'Metric':<25} | {'Score':<8} | {'Formula':<38}")
        print("-" * 90)
        
        print(f"{'Recommendation Accuracy':<25} | {rec_score:>6.2f}% | {'Correct/Total Recommendations * 100':<38}")
        print(f"{'Customization':<25} | {cust_score:>6.2f}% | {'Successful Edits/Total Requests * 100':<38}")
        print(f"{'Try-On Accuracy':<25} | {tryon_score:>6.2f}% | {'Correctly Aligned/Total Images * 100':<38}")
        print("=" * 90 + "\n")
