"""Drawing helpers for the live monitor."""
import cv2

from src.face.recognizer import Status

COLORS = {Status.MATCH: (0, 200, 0), Status.UNCERTAIN: (0, 165, 255), Status.UNKNOWN: (0, 0, 255)}


def draw_faces(frame, faces):
    for f in faces:
        x1, y1, x2, y2 = f.box
        rec = f.recognition
        color = COLORS[rec.status]
        label = rec.name if rec.status == Status.MATCH else rec.status.value
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"{label} ({rec.similarity:.2f})", (x1, max(y1 - 8, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    return frame


def draw_status(frame, lines, warning=None):
    y = 25
    for line in lines:
        cv2.putText(frame, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        y += 22
    if warning:
        cv2.putText(frame, warning, (10, y + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return frame