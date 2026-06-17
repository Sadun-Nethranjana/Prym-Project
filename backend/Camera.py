import cv2
import numpy as np
import time
import requests

# ================= USER SETTINGS =================
CAM_INDEX = 0

# ROI: keep ONLY the belt area + a little margin
ROI_X, ROI_Y, ROI_W, ROI_H = 60, 60, 520, 360

# Counting line position inside ROI (0.0 left -> 1.0 right)
LINE_X_RATIO = 0.55

# Belt detection (background is black)
BELT_MIN_AREA = 8000
BELT_CLOSE_K = 11

# Mark detection (dark marks inside belt)
MARK_OPEN_K = 3
MARK_CLOSE_K = 7
MARK_MIN_AREA = 120

# -------- Vertical-only filtering --------
# We only want defects PARALLEL to the vertical counting line
MIN_VERTICAL_RATIO = 2.0   # h / w must be at least this much
MAX_MARK_WIDTH = 25        # reject thick / shadow-like objects
MIN_MARK_HEIGHT = 5      # reject tiny blobs
# ----------------------------------------

# Counting stability
LINE_BAND_PX = 10
PIXELS_IN_BAND_THRESH = 200
MIN_TIME_BETWEEN_COUNTS = 0.35
# ==================================================


def send_defect_to_backend(defect_count):
    url = "http://127.0.0.1:8000/camera_update"

    data = {
        "job_id": 1,
        "increment": 1,
    }

    try:
        response = requests.post(url, json=data)
        print(response.text)
    except Exception as e:
        print(e)


def largest_contour(bin_img):
    contours, _ = cv2.findContours(bin_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def build_belt_mask(roi_bgr):
    """
    Belt mask from black background:
    - threshold to separate belt from black
    - keep largest contour and fill it
    """
    gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    gray_blur = cv2.GaussianBlur(gray, (5, 5), 0)

    _, th = cv2.threshold(gray_blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    k = cv2.getStructuringElement(cv2.MORPH_RECT, (BELT_CLOSE_K, BELT_CLOSE_K))
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, k, iterations=2)

    cnt = largest_contour(th)
    if cnt is None or cv2.contourArea(cnt) < BELT_MIN_AREA:
        return None, th

    belt_mask = np.zeros_like(th)
    cv2.drawContours(belt_mask, [cnt], -1, 255, thickness=-1)
    return belt_mask, th


def detect_marks_in_belt(roi_bgr, belt_mask):
    """
    Detect darker-than-belt marks:
    - apply belt mask
    - adaptive threshold (inverted) -> dark becomes white
    - morphology cleanup
    - keep ONLY vertical blobs
    """
    gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)

    masked = gray.copy()
    masked[belt_mask == 0] = 255  # outside belt forced bright

    mark_bin = cv2.adaptiveThreshold(
        masked, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        41,
        10
    )

    k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (MARK_OPEN_K, MARK_OPEN_K))
    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (MARK_CLOSE_K, MARK_CLOSE_K))
    mark_bin = cv2.morphologyEx(mark_bin, cv2.MORPH_OPEN, k_open, iterations=1)
    mark_bin = cv2.morphologyEx(mark_bin, cv2.MORPH_CLOSE, k_close, iterations=1)

    contours, _ = cv2.findContours(mark_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    good = []
    filtered_mask = np.zeros_like(mark_bin)

    for c in contours:
        area = cv2.contourArea(c)
        if area < MARK_MIN_AREA:
            continue

        x, y, w, h = cv2.boundingRect(c)

        # --- ONLY keep vertical things ---
        vertical_ratio = h / (w + 1e-6)

        if vertical_ratio < MIN_VERTICAL_RATIO:
            continue

        if w > MAX_MARK_WIDTH:
            continue

        if h < MIN_MARK_HEIGHT:
            continue

        good.append((c, (x, y, w, h), area, vertical_ratio))
        cv2.drawContours(filtered_mask, [c], -1, 255, thickness=-1)

    return filtered_mask, good


def main():
    cap = cv2.VideoCapture(CAM_INDEX)
    if not cap.isOpened():
        print("ERROR: Camera not found. Try CAM_INDEX=1")
        return

    defect_count = 0
    last_count_time = 0.0
    in_band_prev = False

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        disp = frame.copy()

        # ROI
        cv2.rectangle(disp, (ROI_X, ROI_Y), (ROI_X + ROI_W, ROI_Y + ROI_H), (255, 255, 0), 2)
        roi = frame[ROI_Y:ROI_Y + ROI_H, ROI_X:ROI_X + ROI_W]

        # Counting line (VERTICAL because belt moves left->right)
        line_x = int(ROI_W * LINE_X_RATIO)
        cv2.line(disp, (ROI_X + line_x, ROI_Y), (ROI_X + line_x, ROI_Y + ROI_H), (0, 255, 255), 2)

        belt_mask, belt_thresh_preview = build_belt_mask(roi)

        status = "NO BELT"
        mark_bin = np.zeros((ROI_H, ROI_W), dtype=np.uint8)
        marks = []

        if belt_mask is not None:
            status = "BELT OK"
            mark_bin, marks = detect_marks_in_belt(roi, belt_mask)

            # Draw belt outline
            belt_edges = cv2.Canny(belt_mask, 50, 150)
            disp_roi = disp[ROI_Y:ROI_Y + ROI_H, ROI_X:ROI_X + ROI_W]
            disp_roi[belt_edges > 0] = (0, 255, 255)

            # Draw detected marks
            for (c, (x, y, w, h), area, vr) in marks:
                cv2.rectangle(
                    disp,
                    (ROI_X + x, ROI_Y + y),
                    (ROI_X + x + w, ROI_Y + y + h),
                    (0, 0, 255), 2
                )

            # === COUNT logic (VERTICAL band) ===
            x0 = max(0, line_x - LINE_BAND_PX)
            x1 = min(ROI_W, line_x + LINE_BAND_PX)

            band = mark_bin[:, x0:x1]
            pixels_in_band = int(np.count_nonzero(band))

            in_band_now = (pixels_in_band >= PIXELS_IN_BAND_THRESH)

            now = time.time()
            if (not in_band_prev) and in_band_now and (now - last_count_time > MIN_TIME_BETWEEN_COUNTS):
                defect_count += 1
                last_count_time = now
                send_defect_to_backend(defect_count)

            in_band_prev = in_band_now

            # Show counting band
            cv2.rectangle(
                disp,
                (ROI_X + x0, ROI_Y),
                (ROI_X + x1, ROI_Y + ROI_H),
                (255, 0, 0), 2
            )

            cv2.putText(disp, f"BandPixels: {pixels_in_band}", (20, 150),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        else:
            in_band_prev = False

        # Overlay text
        cv2.putText(disp, f"Defect Count: {defect_count}", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        cv2.putText(disp, status, (20, 85),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    (0, 255, 0) if belt_mask is not None else (0, 0, 255), 2)

        # Headless mode: do not open any GUI windows when the camera is used by the web frontend.
        # The detection results are sent through /camera_update only.

    cap.release()


if __name__ == "__main__":
    main()