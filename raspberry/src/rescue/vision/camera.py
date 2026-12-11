"""USB and Picamera2 frame capture with three-frame temporal consistency filtering."""
from __future__ import annotations

import asyncio
import math
import cv2

from .detector import VictimDetector


class Camera:
    def __init__(self, device=0, side: int = 0, backend: str = "usb"):
        self.side = side
        self.backend = backend
        if backend == "csi":
            from picamera2 import Picamera2
            self.camera = Picamera2(device)
            self.camera.configure(self.camera.create_video_configuration(main={"format": "RGB888", "size": (640, 480)}))
            self.camera.start()
        elif backend == "usb":
            self.camera = cv2.VideoCapture(device)
            if not self.camera.isOpened():
                self.camera.release()
                raise OSError(f"Cannot open camera {device}")
        else:
            raise ValueError("Camera backend must be usb or csi")

    def read(self):
        if self.backend == "csi":
            return self.camera.capture_array()
        ok, image = self.camera.read()
        if not ok:
            raise OSError("Camera acquisition failed")
        return image

    async def detections(self, detector: VictimDetector, distance_mm: float | None):
        confirmed = None
        for _ in range(3):
            image = await asyncio.to_thread(self.read)
            current = await asyncio.to_thread(detector.detect, image, distance_mm)
            if confirmed is None:
                confirmed = current
            else:
                confirmed = [candidate for candidate in current if any(
                    previous.kind == candidate.kind and previous.health == candidate.health
                    and math.dist(previous.center, candidate.center) <= min(previous.radius, candidate.radius) * 0.25
                    for previous in confirmed
                )]
            if not confirmed:
                return []
        return confirmed

    def close(self):
        if self.backend == "csi":
            self.camera.stop()
            self.camera.close()
        else:
            self.camera.release()
