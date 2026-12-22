from collections import defaultdict, deque
from dataclasses import dataclass

import numpy as np

from app.schemas import TelemetryEvent

WINDOW = 200
MIN_SAMPLES = 30
Z_THRESHOLD = 3.0
LATENCY_FLOOR_MS = 500.0
MIN_STD_MS = 1.0  # avoids dividing by ~0 when traffic is unnaturally flat


@dataclass(frozen=True)
class Verdict:
    is_anomaly: bool
    reason: str
    z_score: float | None


class AnomalyDetector:
    """Per-service rolling Z-score plus an error-status rule."""

    def __init__(
        self,
        window: int = WINDOW,
        min_samples: int = MIN_SAMPLES,
        z_threshold: float = Z_THRESHOLD,
        latency_floor_ms: float = LATENCY_FLOOR_MS,
    ) -> None:
        self.min_samples = min_samples
        self.z_threshold = z_threshold
        self.latency_floor_ms = latency_floor_ms
        self._windows: dict[str, deque] = defaultdict(lambda: deque(maxlen=window))

    def _z_score(self, key: str, latency_ms: float) -> float | None:
        window = self._windows[key]
        if len(window) < self.min_samples:
            return None  # still warming up
        values = np.fromiter(window, dtype=float)
        std = max(float(values.std()), MIN_STD_MS)
        return (latency_ms - float(values.mean())) / std

    def evaluate(self, event: TelemetryEvent) -> Verdict:
        key = f"{event.service}|{event.endpoint}"
        z = self._z_score(key, event.latency_ms)

        # Rule 1: failure statuses are always incidents. Never learn from them.
        if event.status_code >= 500 or event.status_code == 429:
            return Verdict(True, "error_status", z)

        unusual = z is not None and z >= self.z_threshold

        # Rule 2: statistically unusual AND slow enough to matter.
        if unusual and event.latency_ms >= self.latency_floor_ms:
            return Verdict(True, "latency_outlier", z)

        # Normal (or harmless jitter): safe to learn from.
        self._windows[key].append(event.latency_ms)
        reason = "jitter_ignored" if unusual else "normal"
        return Verdict(False, reason, z)