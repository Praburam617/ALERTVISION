"""Threaded video capture: a background thread keeps only the newest frame."""
import logging
import threading
import time

import cv2

from config import settings

log = logging.getLogger(__name__)


class VideoStream:
    def __init__(self, source=None):
        self.source = settings.camera_source() if source is None else source
        self._cap = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._frame = None
        self._frame_id = 0
        self.connected = False
        self.failed = False        # True once reconnecting has given up
        self.reconnects = 0

    def _open(self) -> bool:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        if isinstance(self.source, int):
            cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
        else:
            cap = cv2.VideoCapture(self.source)    # video file or stream URL
        if not cap.isOpened():
            cap.release()
            return False
        if isinstance(self.source, int):
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)        # some backends ignore this
        self._cap = cap
        return True

    def start(self):
        if not self._open():
            # The source is not printed: a stream URL can contain a password.
            raise RuntimeError("Could not open the camera or video source")
        self.connected = True
        self._thread = threading.Thread(target=self._loop, name="VideoStream", daemon=True)
        self._thread.start()
        return self

    def _loop(self):
        failed_reads = 0
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if ok and frame is not None:
                failed_reads = 0
                with self._lock:
                    self._frame = frame
                    self._frame_id += 1
                self.connected = True
                continue
            failed_reads += 1
            self.connected = False
            if failed_reads >= settings.RECONNECT_AFTER_FAILED_READS:
                if not self._reconnect():
                    self.failed = True
                    log.error("Camera lost and could not be reopened. Stopping.")
                    break
                failed_reads = 0
            else:
                time.sleep(0.01)

    def _reconnect(self) -> bool:
        for attempt in range(1, settings.RECONNECT_MAX_ATTEMPTS + 1):
            if self._stop.is_set():
                return False
            log.warning("Camera read failed, reconnecting (attempt %d/%d)",
                        attempt, settings.RECONNECT_MAX_ATTEMPTS)
            time.sleep(settings.RECONNECT_DELAY_SEC)
            if self._open():
                self.reconnects += 1
                log.info("Reconnected")
                return True
        return False

    def read(self):
        """Return (newest frame copy, frame id). (None, 0) until the first frame arrives."""
        with self._lock:
            if self._frame is None:
                return None, 0
            return self._frame.copy(), self._frame_id

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self.connected = False

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()