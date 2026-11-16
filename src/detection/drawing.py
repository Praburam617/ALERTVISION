"""Drawing helpers: boxes, labels and confidence scores on a frame."""
import cv2

from config import settings

GREEN = (0, 200, 0)
GREY = (160, 160, 160)


def draw_detections(frame, detections):
    for det in detections:
        x1, y1, x2, y2 = det.box
        color = GREEN if det.label in settings.HIGHLIGHT_CLASSES else GREY
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        text = f"{det.label} {det.confidence:.2f}"
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        top = max(y1 - h - 6, 0)
        cv2.rectangle(frame, (x1, top), (x1 + w + 4, top + h + 6), color, -1)
        cv2.putText(frame, text, (x1 + 2, top + h + 1),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    return frame