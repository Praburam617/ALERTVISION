"""Bridge adapter connecting the web app's camera management to the Pipeline & VideoStream."""
import logging
import threading
import time
from pathlib import Path

from config import settings
from src.video.capture import VideoStream
from src.video.pipeline import Pipeline

log = logging.getLogger(__name__)

class MonitorCameraManager:
    """Manages a background thread running the VideoStream + Pipeline loop."""
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self.stream = None
        self.pipeline = None
        self.last_frame = None
        self.fps = 0.0
        self.reconnects = 0
        self.errors = 0
        self._running = False

    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.is_running():
            log.warning("Monitor camera is already running.")
            return

        self._stop_event.clear()
        self.pipeline = Pipeline()
        try:
            self.stream = VideoStream().start()
        except Exception as err:
            log.error("Failed to start VideoStream: %s", err)
            raise RuntimeError(f"Camera start failed: {err}") from err

        self._running = True
        self._thread = threading.Thread(target=self._worker_loop, daemon=True, name="MonitorCameraWorker")
        self._thread.start()
        log.info("Monitor camera pipeline started")

    def stop(self):
        if not self.is_running():
            self._running = False
            return

        self._stop_event.set()
        self._running = False
        if self._thread:
            self._thread.join(timeout=3.0)
        if self.stream:
            self.stream.stop()
        log.info("Monitor camera pipeline stopped")

    def _worker_loop(self):
        last_id = 0
        frame_times = []
        last_time = time.perf_counter()

        while not self._stop_event.is_set():
            if self.stream.failed:
                log.error("Camera stream failed permanently in background worker.")
                self.errors += 1
                break

            frame, frame_id = self.stream.read()
            if frame is None or frame_id == last_id:
                time.sleep(0.01)
                continue

            last_id = frame_id
            try:
                result = self.pipeline.process(frame)
                self.last_frame = frame

                now = time.perf_counter()
                dt = now - last_time
                if dt > 0:
                    current_fps = 1.0 / dt
                    self.fps = current_fps if self.fps == 0 else 0.9 * self.fps + 0.1 * current_fps
                last_time = now
            except Exception as err:
                self.errors += 1
                log.error("Error processing frame in monitor worker: %s", err)

        self._running = False

# Global singleton factory required by web app config
_manager = None

def make_camera(settings=None):
    global _manager
    if _manager is None:
        _manager = MonitorCameraManager()
    return _manager