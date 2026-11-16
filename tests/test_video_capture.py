import time

import cv2
import numpy as np
import pytest

from config import settings
from src.video.capture import VideoStream


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (64, 48))
    for i in range(30):
        writer.write(np.full((48, 64, 3), i * 8, dtype=np.uint8))
    writer.release()
    assert path.exists() and path.stat().st_size > 0
    return str(path)


@pytest.fixture(autouse=True)
def fast_reconnect(monkeypatch):
    monkeypatch.setattr(settings, "RECONNECT_AFTER_FAILED_READS", 3)
    monkeypatch.setattr(settings, "RECONNECT_DELAY_SEC", 0.05)
    monkeypatch.setattr(settings, "RECONNECT_MAX_ATTEMPTS", 3)


def wait_for(condition, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_missing_source_raises(tmp_path):
    with pytest.raises(RuntimeError):
        VideoStream(source=str(tmp_path / "missing.avi")).start()


def test_read_before_start_returns_none():
    assert VideoStream(source="unused").read() == (None, 0)


def test_frames_arrive_with_increasing_ids(clip):
    with VideoStream(source=clip) as stream:
        assert wait_for(lambda: stream.read()[0] is not None)
        frame, first_id = stream.read()
        assert frame.shape == (48, 64, 3)
        assert wait_for(lambda: stream.read()[1] > first_id)


def test_reconnects_after_end_of_file(clip):
    with VideoStream(source=clip) as stream:
        assert wait_for(lambda: stream.reconnects >= 1)
        assert not stream.failed


def test_gives_up_when_source_cannot_be_reopened(clip):
    stream = VideoStream(source=clip)
    real_open, calls = stream._open, {"n": 0}

    def open_once():                       # works for the first open, fails afterwards
        calls["n"] += 1
        return real_open() if calls["n"] == 1 else False

    stream._open = open_once
    stream.start()
    try:
        assert wait_for(lambda: stream.failed)
    finally:
        stream.stop()


def test_stop_ends_thread_and_releases_source(clip):
    stream = VideoStream(source=clip).start()
    stream.stop()
    assert not stream._thread.is_alive()
    assert stream._cap is None