from ultralytics import YOLO
import cv2
import serial
import time
import numpy as np
from datetime import datetime

# ================= CONFIG =================
COM_PORT = 'COM6'
BAUD_RATE = 9600
URL = "http://192.168.43.154:81/stream"
MODEL_PATH = "yolov8n.pt"

WAIT_TIME_REQUIRED = 3.0
PEDESTRIAN_CROSS_TIME = 15.0
VEHICLE_PASS_TIME = 10.0
MISS_TOLERANCE = 0.7
MIN_AREA = 25000
# =========================================

# ============ MODERN THEME (BGR) ==========
CLR_BG     = (18, 22, 30)     # Deep navy
CLR_PANEL  = (28, 34, 48)
CLR_CARD   = (36, 44, 64)
CLR_TEXT   = (235, 240, 255)
CLR_ACCENT = (0, 180, 255)
CLR_GREEN  = (0, 220, 140)
CLR_AMBER  = (0, 165, 255)
CLR_RED    = (80, 80, 255)
CLR_BLACK = (0, 0, 0)
DARK_GREEN = (0, 120, 0)   # BGR format (dark green)



# ---------- CARD COLORS (BGR) ----------
CARD_BLUE   = (200, 120, 0)    # Light Blue
CARD_PURPLE = (180, 80, 180)   # Purple
CARD_GREEN  = (120, 200, 120)  # Pista Green
CARD_ORANGE = (0, 170, 255)    # Soft Orange
CARD_GRAY   = (50, 55, 70)     # Neutral

# ---------- SERIAL ----------
try:
    arduino = serial.Serial(COM_PORT, BAUD_RATE, timeout=0.2)
    time.sleep(0.5)
    print("[INFO] Arduino connected")
except:
    arduino = None
    print("[WARN] Arduino not connected")

def send_arduino_byte(b):
    if arduino:
        try:
            arduino.write(b)
        except:
            pass

# ---------- CAMERA ----------
print("[INFO] Connecting to ESP32-CAM...")
cap = cv2.VideoCapture(URL)
while not cap.isOpened():
    time.sleep(1)
    cap = cv2.VideoCapture(URL)
print("[INFO] ESP32-CAM connected")

# ---------- MODEL ----------
model = YOLO(MODEL_PATH)

# ---------- WINDOW ----------
WIN_NAME = "Smart Zebra Crossing AI"

cv2.namedWindow(WIN_NAME, cv2.WINDOW_NORMAL)
cv2.resizeWindow(WIN_NAME, 1280, 720)

# ---------- STATES ----------
waiting_start_time = None
pedestrian_crossing_active = False
pedestrian_cross_until = 0.0
vehicle_mode_active = False
vehicle_pass_until = 0.0
vehicle_on_zebra = False
last_seen_time = None

vehicle_on_zebra = False
vehicle_warning_until = 0.0   # timer
VEHICLE_WARNING_TIME = 3.0    # seconds
vehicle_lock_active = False


frame_count = 0
fps = 0
t0 = time.time()

# ---------- UI HELPERS ----------
def draw_card(img, x, y, w, h, title, value, value_color, bg_color):
    cv2.rectangle(img, (x, y), (x+w, y+h), bg_color, -1)
    cv2.rectangle(img, (x, y), (x+w, y+h), (255, 255, 255), 1)
    cv2.putText(img, title, (x+12, y+28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1)
    cv2.putText(img, value, (x+12, y+65),
                cv2.FONT_HERSHEY_DUPLEX, 0.9, value_color, 2)

# ================= MAIN LOOP =================
while True:
    ret, frame = cap.read()
    now = time.time()
    if not ret:
        continue

    # ---------- DYNAMIC WINDOW SIZE ----------
    _, _, WIN_W, WIN_H = cv2.getWindowImageRect(WIN_NAME)
    if WIN_W <= 0 or WIN_H <= 0:  # Default if window is minimized
        WIN_W, WIN_H = 19200, 1080
        
    SIDEBAR_W = int(WIN_W * 0.28)
    CAM_W = WIN_W - SIDEBAR_W - 40
    CAM_H = WIN_H - 170

    # ---------- SERIAL INPUT ----------
    if arduino and arduino.in_waiting:
        try:
            msg = arduino.readline().decode().strip()
            # 🔴 Trigger ONLY once
            if msg == "VEHICLE_ON_ZEBRA" and not vehicle_lock_active:
                vehicle_on_zebra = True
                vehicle_lock_active = True
                vehicle_warning_until = now + VEHICLE_WARNING_TIME

            elif msg == "ZEBRA_CLEAR":
                vehicle_on_zebra = False
        except:
            pass
        
    if vehicle_lock_active:
        pedestrian_crossing_active = False
        waiting_start_time = None


# ---------- AUTO RESET VEHICLE WARNING ----------
    if vehicle_lock_active and now >= vehicle_warning_until:
        vehicle_on_zebra = False
        vehicle_lock_active = False


    # ---------- SAFETY OVERRIDE ----------
    if vehicle_on_zebra:
        pedestrian_crossing_active = False
        waiting_start_time = None

    # ---------- RESIZE CAMERA ----------
    h0, w0 = frame.shape[:2]
    scale = min(CAM_W/w0, CAM_H/h0)
    cam_frame = cv2.resize(frame, (int(w0*scale), int(h0*scale)))

    # ---------- YOLO DETECTION ----------
    person_detected = False
    person_count = 0

    results = model(cam_frame, stream=False, verbose=False)
    for r in results:
        for box in r.boxes:
            if int(box.cls[0]) == 0:  # Class 0 is 'person'
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                area = (x2-x1)*(y2-y1)
                # Only count if person is in the lower half (near zebra)
                if area > MIN_AREA and y2 > cam_frame.shape[0]//2:
                    person_detected = True
                    person_count += 1
                    cv2.rectangle(cam_frame, (x1, y1), (x2, y2), CLR_GREEN, 2)

    # ---------- STATE LOGIC ----------
    if pedestrian_crossing_active:
        if now >= pedestrian_cross_until:
            pedestrian_crossing_active = False
            vehicle_mode_active = True
            vehicle_pass_until = now + VEHICLE_PASS_TIME
            send_arduino_byte(b'V')
        person_detected = False  # Ignore new triggers while active

    elif vehicle_mode_active:
        if now >= vehicle_pass_until:
            vehicle_mode_active = False
            send_arduino_byte(b'N')
        person_detected = False

    elif not vehicle_lock_active:
        if person_detected:
            if waiting_start_time is None:
                waiting_start_time = now
            elif now - waiting_start_time >= WAIT_TIME_REQUIRED:
                pedestrian_crossing_active = True
                pedestrian_cross_until = now + PEDESTRIAN_CROSS_TIME
                send_arduino_byte(b'P')
                waiting_start_time = None
        else:
            # Check if person was just lost briefly
            if not (last_seen_time and now-last_seen_time < MISS_TOLERANCE):
                waiting_start_time = None

    last_seen_time = now if person_detected else last_seen_time

    # ---------- FPS CALCULATION ----------
    frame_count += 1
    if now - t0 >= 1:
        fps = frame_count
        frame_count = 0
        t0 = now

    # ---------- TIME & DATE ----------
    dt = datetime.now()
    date_str = dt.strftime("%d %b %Y")
    time_str = dt.strftime("%H:%M:%S")

    # ---------- UI CANVAS ----------
    canvas = np.full((WIN_H, WIN_W, 3), CLR_BG, np.uint8)
    cv2.rectangle(canvas, (0, 0), (SIDEBAR_W, WIN_H), CLR_PANEL, -1)

    # ---------- SIDEBAR CONTENT ----------
    cv2.putText(canvas, "ZEBRA CROSSING MONITOR", (30, 50),
                cv2.FONT_HERSHEY_DUPLEX, 0.8, CLR_ACCENT, 2)

    # FPS CARD
    draw_card(canvas, 30, 90, SIDEBAR_W-60, 90, "FPS", str(fps), CLR_TEXT, CARD_BLUE)

    # PERSON COUNT CARD
    draw_card(canvas, 30, 200, SIDEBAR_W-60, 90, "PERSONS", str(person_count), CLR_TEXT, DARK_GREEN)

    # ---------- DYNAMIC STATUS LOGIC ----------
    if vehicle_on_zebra:
        status, sub = "VEHICLE ON ZEBRA", "Safety Lock Active"
        status_bg = CARD_PURPLE
    elif pedestrian_crossing_active:
        status, sub = "PEDESTRIAN CROSSING", f"{pedestrian_cross_until-now:.1f}s remaining"
        status_bg = CARD_GREEN
    elif vehicle_mode_active:
        status, sub = "VEHICLE PASSING", f"{vehicle_pass_until-now:.1f}s remaining"
        status_bg = CARD_ORANGE
    elif waiting_start_time:
        status, sub = "WAITING", f"{now-waiting_start_time:.1f}s"
        status_bg = CLR_CARD
    else:
        status, sub = "SYSTEM READY", "Monitoring Zebra Line"
        status_bg = CARD_GRAY

    # STATUS CARD
    draw_card(canvas, 30, 310, SIDEBAR_W-60, 110, status, sub, CLR_TEXT, status_bg)

    # DATE AND TIME (Bottom Sidebar)
    cv2.putText(canvas, date_str, (30, WIN_H-60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, CLR_TEXT, 1)
    cv2.putText(canvas, time_str, (30, WIN_H-30), cv2.FONT_HERSHEY_DUPLEX, 0.8, CLR_ACCENT, 2)

    # ---------- CAMERA FEED PLACEMENT ----------
    cam_x, cam_y = SIDEBAR_W + 20, 60

    # ---- CAMERA BORDER (WHITE) ----
    border_thickness = 1
    cv2.rectangle(
        canvas,
        (cam_x - border_thickness, cam_y - border_thickness),
        (cam_x + cam_frame.shape[1] + border_thickness,
         cam_y + cam_frame.shape[0] + border_thickness),
        (220, 220, 220),   # WHITE border (BGR)
        border_thickness
    )

    # Guard against resize overlap
    fh, fw = cam_frame.shape[:2]
    canvas[cam_y:cam_y+fh, cam_x:cam_x+fw] = cam_frame

    # LIVE BADGE (Blinking)
    if int(now * 2) % 2 == 0:
        cv2.rectangle(canvas, (cam_x+20, cam_y+20), (cam_x+110, cam_y+50), CLR_RED, -1)
        cv2.putText(canvas, "LIVE", (cam_x+40, cam_y+42),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    cv2.imshow(WIN_NAME, canvas)
    if cv2.waitKey(1) & 0xFF == 27:  # ESC to exit
        break

# ---------- CLEANUP ----------
cap.release()
cv2.destroyAllWindows()
if arduino:
    arduino.close()
