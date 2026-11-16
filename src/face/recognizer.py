"""Decides match / uncertain / unknown. Never forces an identity."""
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import numpy as np

from config import settings


class Status(str, Enum):
    MATCH = "match"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


@dataclass
class Recognition:
    status: Status
    name: Optional[str]          # set ONLY when status is MATCH
    person_id: Optional[str]
    similarity: float            # similarity to the closest registered person
    runner_up: float             # similarity to the second closest (0 if none)
    closest_name: Optional[str]  # for logs and tuning only, never shown as an identity


class FaceRecognizer:
    def __init__(self, registry):
        self.registry = registry
        self.reload()

    def reload(self):
        self._gallery = self.registry.gallery()

    def identify(self, embedding: np.ndarray) -> Recognition:
        scores = []
        for pid, name, matrix in self._gallery:
            scores.append((float(np.max(matrix @ embedding)), pid, name))
        if not scores:
            return Recognition(Status.UNKNOWN, None, None, 0.0, 0.0, None)

        scores.sort(reverse=True)
        best_sim, best_id, best_name = scores[0]
        runner_up = scores[1][0] if len(scores) > 1 else 0.0

        if best_sim >= settings.FACE_MATCH_SIMILARITY:
            if len(scores) > 1 and best_sim - runner_up < settings.FACE_MARGIN_BETWEEN_PEOPLE:
                status = Status.UNCERTAIN           # two people look similarly close
            else:
                status = Status.MATCH
        elif best_sim >= settings.FACE_UNCERTAIN_SIMILARITY:
            status = Status.UNCERTAIN
        else:
            status = Status.UNKNOWN

        is_match = status == Status.MATCH
        return Recognition(status, best_name if is_match else None,
                           best_id if is_match else None, best_sim, runner_up, best_name)