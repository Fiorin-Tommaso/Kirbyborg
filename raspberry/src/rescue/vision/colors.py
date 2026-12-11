"""LAB/HSV color classifier and five-color calibration helper for cognitive targets."""
from __future__ import annotations

import cv2
import numpy as np

COLOR_BGR = {
    "black": (10, 10, 10), "red": (0, 0, 220), "yellow": (0, 220, 220),
    "green": (0, 170, 0), "blue": (220, 0, 0),
}


class ColorClassifier:
    def __init__(self, calibration: dict | None = None, max_lab_distance: float = 45):
        self.calibration = calibration
        self.max_lab_distance = max_lab_distance

    def classify(self, bgr) -> str | None:
        color = np.array(bgr, dtype=np.uint8).reshape(1, 1, 3)
        if self.calibration:
            lab = cv2.cvtColor(color, cv2.COLOR_BGR2LAB)[0, 0].astype(float)
            ranked = [
                (float(np.linalg.norm(lab - np.asarray(ref))), name)
                for name, ref in self.calibration.items()
            ]
            distance, name = min(ranked)
            return name if distance <= self.max_lab_distance else None
        h, s, v = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)[0, 0]
        if v < 55:
            return "black"
        if s < 75:
            return None
        if h <= 10 or h >= 170:
            return "red"
        if 18 <= h <= 38:
            return "yellow"
        if 40 <= h <= 88:
            return "green"
        if 95 <= h <= 135:
            return "blue"
        return None

    @staticmethod
    def calibrate(samples: dict[str, list]) -> dict:
        if set(samples) != set(COLOR_BGR):
            raise ValueError("Calibration requires all five known colors")
        result = {}
        for name, colors in samples.items():
            if name not in COLOR_BGR or not colors:
                raise ValueError("Five known colors require nonempty samples")
            converted = cv2.cvtColor(np.asarray(colors, dtype=np.uint8).reshape(-1, 1, 3), cv2.COLOR_BGR2LAB)
            result[name] = np.median(converted[:, 0, :], axis=0).tolist()
        return result
