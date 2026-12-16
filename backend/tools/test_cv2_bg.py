import io
import cv2
import numpy as np
from PIL import Image

def remove_background_from_bytes(img_bytes):
    """
    Remove background from image bytes using rembg if available,
    or precise OpenCV flood fill from border corners to ensure pure transparent PNG.
    """
    try:
        from rembg import remove
        return remove(img_bytes)
    except Exception:
        pass

    try:
        # Load image with PIL to retain RGBA
        pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
        np_img = np.array(pil_img)
        h, w = np_img.shape[:2]

        # BGR image for OpenCV processing
        bgr = cv2.cvtColor(np_img, cv2.COLOR_RGBA2BGR)

        # Flood fill mask (2 pixels wider and taller as required by cv2.floodFill)
        ff_mask = np.zeros((h + 2, w + 2), np.uint8)

        # Seed points: 4 corners and midpoints along edges
        seeds = [
            (0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
            (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)
        ]

        # Tolerances for background color variance (AI studio white/light backgrounds)
        lo_diff = (30, 30, 30)
        up_diff = (30, 30, 30)

        for seed in seeds:
            # Only flood fill if seed point is light/white (e.g. average RGB > 200)
            b, g, r = bgr[seed[1], seed[0]]
            if int(r) + int(g) + int(b) > 550: # Avg > ~183
                cv2.floodFill(
                    bgr,
                    ff_mask,
                    seed,
                    (0, 0, 0),
                    loDiff=lo_diff,
                    upDiff=up_diff,
                    flags=cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
                )

        # Extract the background mask (where floodFill painted 255 in ff_mask)
        bg_mask = (ff_mask[1:h+1, 1:w+1] == 255)

        # Set alpha to 0 for background pixels
        np_img[bg_mask, 3] = 0

        result_pil = Image.fromarray(np_img, mode="RGBA")
        out_buf = io.BytesIO()
        result_pil.save(out_buf, format="PNG")
        return out_buf.getvalue()
    except Exception as e:
        print("OpenCV BG Removal Error:", e)
        return img_bytes

if __name__ == "__main__":
    print("CV2 version:", cv2.__version__)
