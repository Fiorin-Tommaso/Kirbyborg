"""Smiley and cognitive-target victim detector with affine ellipse rectification."""
from __future__ import annotations

from dataclasses import dataclass
import math

import cv2
import numpy as np
from .colors import ColorClassifier
from ..scoring import cognitive_health


@dataclass
class Detection:
    kind: str
    health: str
    confidence: float
    center: tuple[float, float]
    radius: float
    colors: list[str] | None = None
    distance_mm: float | None = None


class VictimDetector:
    def __init__(self, confidence_threshold: float = 0.75, calibration: dict | None = None):
        self.confidence_threshold = confidence_threshold
        self.colors = ColorClassifier(calibration)

    def cognitive(self, image, center: tuple[float, float], radius: float) -> Detection | None:
        if radius < 10:
            return None
        classified = []
        agreements = []
        for fraction in (0.1, 0.3, 0.5, 0.7, 0.9):
            samples = []
            for angle in np.linspace(0, 2 * np.pi, 48, endpoint=False):
                x = int(round(center[0] + math.cos(angle) * fraction * radius))
                y = int(round(center[1] + math.sin(angle) * fraction * radius))
                if not (1 <= x < image.shape[1] - 1 and 1 <= y < image.shape[0] - 1):
                    return None
                sample = np.median(image[y-1:y+2, x-1:x+2].reshape(-1, 3), axis=0)
                samples.append(self.colors.classify(sample))
            names = {name for name in samples if name is not None}
            if not names:
                return None
            majority = max(names, key=samples.count)
            agreement = samples.count(majority) / len(samples)
            if agreement < self.confidence_threshold:
                return None
            classified.append(majority)
            agreements.append(agreement)
        health = cognitive_health(classified)
        if health is None:
            return None
        return Detection("cognitive", health, min(agreements), center, radius, classified)

    def smiley(self, image, center: tuple[float, float], radius: float) -> Detection | None:
        if radius < 15:
            return None
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        _, dark = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        yy, xx = np.indices(gray.shape)
        dark[((xx - center[0]) ** 2 + (yy - center[1]) ** 2) > (radius * 0.82) ** 2] = 0
        count, labels, stats, centroids = cv2.connectedComponentsWithStats(dark)
        min_area = radius ** 2 * 0.002
        pieces = [(i, stats[i], centroids[i]) for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] > min_area]
        if len(pieces) != 3:
            return None
        mouth = max(pieces, key=lambda item: item[1][cv2.CC_STAT_AREA])
        eyes = [piece for piece in pieces if piece[0] != mouth[0]]
        first, second = eyes[0][2], eyes[1][2]
        baseline = second - first
        separation = np.linalg.norm(baseline)
        if not 0.35 * radius < separation < 0.85 * radius:
            return None
        axis = baseline / separation
        vertical = np.array([-axis[1], axis[0]])
        origin = (first + second) / 2
        if np.dot(mouth[2] - origin, vertical) < 0:
            vertical = -vertical
        if not 0.25 * radius < np.dot(mouth[2] - origin, vertical) < 1.05 * radius:
            return None
        points = np.column_stack(np.where(labels == mouth[0]))[:, ::-1].astype(float) - origin
        xs, ys = points @ axis, points @ vertical
        width = xs.max() - xs.min()
        if not 0.55 * radius < width < 1.2 * radius:
            return None
        bins = np.linspace(xs.min(), xs.max(), 13)
        medians = []
        for low, high in zip(bins[:-1], bins[1:]):
            selected = ys[(xs >= low) & (xs <= high)]
            if selected.size:
                medians.append(((low + high) / 2, float(np.median(selected))))
        if len(medians) < 8:
            return None
        quadratic = np.polyfit(*np.array(medians).T, 2)
        center_y = np.polyval(quadratic, 0)
        edge_y = (np.polyval(quadratic, -width * 0.4) + np.polyval(quadratic, width * 0.4)) / 2
        curvature = (center_y - edge_y) / radius
        health = "stable" if abs(curvature) < 0.05 else "unharmed" if curvature > 0 else "harmed"
        # A6-2: compute confidence from mouth bin coverage and curvature margin
        # instead of returning a fixed 0.9 constant.
        coverage = len(medians) / 12.0
        if health != "stable":
            margin = min(1.0, abs(abs(curvature) - 0.05) / 0.08)
        else:
            margin = max(0.0, 1.0 - abs(curvature) / 0.05)
        confidence = round(max(0.5, min(0.99, 0.55 + 0.25 * coverage + 0.19 * margin)), 4)
        return Detection("smiley", health, confidence, center, radius)

    def detect(self, image, tof_distance_mm: float | None = None) -> list[Detection]:
        if image is None or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("BGR image required")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 40, 120)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 300 or len(contour) < 5:
                continue
            (x, y), (a, b), angle = cv2.fitEllipse(contour)
            if min(a, b) / max(a, b) < 0.65:
                continue
            perimeter = cv2.arcLength(contour, True)
            if perimeter == 0 or 4 * math.pi * area / perimeter ** 2 < 0.65:
                continue
            radius = (a + b) / 4
            center = (x, y)
            radians = math.radians(angle)
            basis = np.array([[math.cos(radians), math.sin(radians)], [-math.sin(radians), math.cos(radians)]])
            linear = np.diag([2 * radius / a, 2 * radius / b]) @ basis
            patch_center = (radius + 20, radius + 20)
            translation = np.asarray(patch_center) - linear @ np.asarray(center)
            transform = np.column_stack((linear, translation)).astype(np.float32)
            size = int(math.ceil(2 * radius + 40))
            patch = cv2.warpAffine(image, transform, (size, size), borderValue=(255, 255, 255))
            detection = self.cognitive(patch, patch_center, radius)
            if detection is None:
                detection = self.smiley(patch, patch_center, radius)
            if detection:
                detection.center = center
            if detection and detection.confidence >= self.confidence_threshold:
                if any(math.dist(detection.center, d.center) < radius * 0.5 for d in detections):
                    continue
                detection.distance_mm = tof_distance_mm if tof_distance_mm and tof_distance_mm > 0 else None
                detections.append(detection)
        return detections
