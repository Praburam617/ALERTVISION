"""Opens the webcam, shows live video and FPS. Press S to save a screenshot, Q to quit."""
import sys
import time
from pathlib import Path
import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings

source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)

if not cap.isOpened():
    sys.exit("ERROR: could not open the camera. Close other apps using it and check Windows camera privacy settings.")

cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

frames, start = 0, time.time()
try:
    while True:
        ok, frame = cap.read()
        if not ok:
            print("WARNING: failed to read a frame, stopping.")
            break
            
        frames += 1
        fps = frames / (time.time() - start)
        
        cv2.putText(frame, f"FPS: {fps:.1f} |  S = screenshot, Q = quit", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                    
        cv2.imshow("AlertVision - Webcam Test", frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord("s"):
            path = settings.LOGS_DIR / "webcam_test.png"
            cv2.imwrite(str(path), frame)
            print("Saved", path)
        elif key == ord("q"):
            break
finally:
    cap.release()  # always free the camera
    cv2.destroyAllWindows()
    
print(f"Frame size: {frame.shape[1]}x{frame.shape[0]}, average FPS: {fps:.1f}")