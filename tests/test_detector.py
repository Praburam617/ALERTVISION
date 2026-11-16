import numpy as np
import pytest

from src.detection.detector import ObjectDetector


@pytest.fixture(scope="module")
def detector():
    return ObjectDetector()


def test_none_frame_raises(detector):
    with pytest.raises(ValueError):
        detector.detect(None)


def test_empty_frame_raises(detector):
    with pytest.raises(ValueError):
        detector.detect(np.zeros((0, 0, 3), dtype=np.uint8))


def test_blank_frame_returns_list(detector):
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    result = detector.detect(blank)
    assert isinstance(result, list)


def test_inference_time_is_recorded(detector):
    detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
    assert detector.last_inference_ms > 0