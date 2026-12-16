import io
import cv2
import numpy as np
from PIL import Image

def clean_jewelry_background(img_bytes):
    """
    Remove both solid studio backgrounds and AI-generated checkerboard grid patterns,
    leaving ONLY the jewelry item on a pure transparent PNG background.
    """
    try:
        from rembg import remove
        # rembg is specifically trained to separate objects from all backgrounds (including checkerboards)
        return remove(img_bytes)
    except Exception:
        pass

    try:
        pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        np_img = np.array(pil_img)
        h, w = np_img.shape[:2]

        bgr = cv2.cvtColor(np_img, cv2.COLOR_RGBA2BGR)
        hsv = cv2.cvtColor(np_img, cv2.COLOR_RGBA2BGR)
        hsv = cv2.cvtColor(hsv, cv2.COLOR_BGR2HSV)

        # In HSV, neutral gray/white/black checkerboard patterns have very low saturation (S < 35).
        # Most jewelry (silver, gold, gems, reflections, metals) has distinct colors or high contrast edges.
        # Let's create a combined mask for background detection:
        
        # 1. Neutral low-saturation background pixels (grays, whites, dark grays)
        sat = hsv[:, :, 1]
        val = hsv[:, :, 2]
        
        # Checkerboard gray tiles typically have saturation < 40 and are not part of rich metallic reflections
        # Also floodfill from outer edges:
        ff_mask = np.zeros((h + 2, w + 2), np.uint8)

        # Grid of border seeds along all 4 edges
        seeds = []
        for x in range(0, w, max(1, w // 20)):
            seeds.append((x, 0))
            seeds.append((x, h - 1))
        for y in range(0, h, max(1, h // 20)):
            seeds.append((0, y))
            seeds.append((w - 1, y))

        # Perform flood fill from all edge seeds with high tolerance to span checkerboard tiles
        for seed in seeds:
            # Check seed color
            b, g, r = bgr[seed[1], seed[0]]
            # Flood fill neutral background colors (where max(r,g,b) - min(r,g,b) is small, i.e. grayish)
            if abs(int(r) - int(g)) < 25 and abs(int(g) - int(b)) < 25:
                cv2.floodFill(
                    bgr,
                    ff_mask,
                    seed,
                    (0, 0, 0),
                    loDiff=(45, 45, 45),
                    upDiff=(45, 45, 45),
                    flags=cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
                )

        bg_mask = (ff_mask[1:h+1, 1:w+1] == 255)

        # 2. Additional pass for un-flooded checkerboard tiles inside loops:
        # Gray tiles in checkerboards have r,g,b values that are nearly equal (chroma < 15) and not pure silver specular highlights
        r_chan, g_chan, b_chan = np_img[:, :, 0], np_img[:, :, 1], np_img[:, :, 2]
        chroma = np.maximum(np.maximum(np.abs(r_chan - g_chan), np.abs(g_chan - b_chan)), np.abs(b_chan - r_chan))
        
        # Checkerboards usually feature gray shades between 30 and 220 with zero chroma
        checker_gray = (chroma < 12) & (sat < 25) & (val < 220) & (val > 30)

        # Combine background masks
        final_bg = bg_mask | checker_gray

        # Apply transparency
        np_img[final_bg, 3] = 0

        result_pil = Image.fromarray(np_img, mode="RGBA")
        out_buf = io.BytesIO()
        result_pil.save(out_buf, format="PNG")
        return out_buf.getvalue()
    except Exception as e:
        print("Checkerboard cleaner error:", e)
        return img_bytes
