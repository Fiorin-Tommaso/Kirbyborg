"""Deterministic OpenCV fixture generator for smiley and cognitive targets."""
from __future__ import annotations

import cv2
import numpy as np
from .colors import COLOR_BGR


def cognitive_target(
    colors: list[str], radius: int = 100,
    brightness: float = 1, noise: float = 0, seed: int = 0,
):
    if len(colors) != 5:
        raise ValueError("Exactly five rings required")
    image = np.full((radius * 2 + 40, radius * 2 + 40, 3), 240, np.uint8)
    center = (radius + 20, radius + 20)
    for index in reversed(range(5)):
        ring_color = COLOR_BGR.get(colors[index], (180, 0, 180))
        cv2.circle(image, center, int(radius * (index + 1) / 5), ring_color, -1, cv2.LINE_AA)
    return perturb(image, brightness, noise, seed)


def smiley(
    health: str, rotation: float = 0, radius: int = 100,
    brightness: float = 1, noise: float = 0, seed: int = 0,
):
    if health not in ("harmed", "stable", "unharmed"):
        raise ValueError("Unknown health")
    size = radius * 2 + 40
    center = (size // 2, size // 2)
    image = np.full((size, size, 3), 240, np.uint8)
    ink = (20, 20, 20)
    cv2.circle(image, center, radius, ink, max(2, radius // 25), cv2.LINE_AA)
    for x in (-0.3, 0.3):
        eye_center = (int(center[0] + x * radius), int(center[1] - 0.25 * radius))
        cv2.circle(image, eye_center, max(3, radius // 13), ink, -1, cv2.LINE_AA)
    amplitude = {"harmed": -0.22, "stable": 0, "unharmed": 0.22}[health]
    xs = np.linspace(-0.45, 0.45, 80)
    ys = 0.27 + amplitude * (1 - (xs / 0.45) ** 2)
    points = np.column_stack((center[0] + xs * radius, center[1] + ys * radius)).astype(np.int32)
    cv2.polylines(image, [points], False, ink, max(3, radius // 25), cv2.LINE_AA)
    matrix = cv2.getRotationMatrix2D(center, rotation, 1)
    image = cv2.warpAffine(image, matrix, (size, size), borderValue=(240, 240, 240))
    return perturb(image, brightness, noise, seed)


def perturb(image, brightness: float, noise: float, seed: int):
    rng = np.random.default_rng(seed)
    return np.clip(image.astype(float) * brightness + rng.normal(0, noise, image.shape), 0, 255).astype(np.uint8)
