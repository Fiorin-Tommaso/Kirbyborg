import asyncio
import json
from pathlib import Path
import pytest
import cv2
import numpy as np

from rescue.vision.colors import COLOR_BGR, ColorClassifier

from rescue.scoring import cognitive_health
from rescue.vision.detector import VictimDetector
from rescue.vision.synthetic import cognitive_target, smiley


@pytest.mark.parametrize("colors,health", [
    (["yellow", "blue", "red", "black", "green"], "unharmed"),
    (["yellow", "yellow", "yellow", "yellow", "blue"], "harmed"),
    (["green", "yellow", "yellow", "yellow", "yellow"], "stable"),
    (["blue"] * 5, None),
    (["magenta"] * 5, None),
])
def test_radial_rings_count_adjacent_colors_separately(colors, health):
    image = cognitive_target(colors, noise=3, seed=4)
    detection = VictimDetector().cognitive(image, (120, 120), 100)
    assert (detection.health if detection else None) == health


@pytest.mark.parametrize("health", ["harmed", "stable", "unharmed"])
@pytest.mark.parametrize("rotation", [0, 45, 90, 135, 180, 270])
def test_rotated_smileys(health, rotation):
    image = smiley(health, rotation, noise=2, brightness=0.8)
    detection = VictimDetector().smiley(image, (120, 120), 100)
    assert detection is not None
    assert detection.health == health


def test_detection_end_to_end_and_false_rejection():
    detector = VictimDetector()
    assert detector.detect(cognitive_target(["yellow", "blue", "red", "black", "green"]))[0].health == "unharmed"
    assert detector.detect(smiley("harmed", 90))[0].health == "harmed"
    assert detector.detect(cognitive_target(["blue"] * 5)) == []


@pytest.mark.parametrize("kind", ["smiley", "cognitive"])
def test_moderate_perspective_rectified(kind):
    image = smiley("stable", 45) if kind == "smiley" else cognitive_target(["yellow", "blue", "red", "black", "green"])
    image = cv2.resize(image, (180, 240))
    detections = VictimDetector().detect(image)
    assert len(detections) == 1
    assert detections[0].kind == kind
    assert detections[0].health == ("stable" if kind == "smiley" else "unharmed")


def test_occlusion_and_white_flash_rejected():
    image = smiley("harmed")
    image[:115, :] = 240
    assert VictimDetector().detect(image) == []
    assert VictimDetector().detect(np.full((240, 240, 3), 255, np.uint8)) == []


def test_all_colors_calibration_required():
    with pytest.raises(ValueError):
        ColorClassifier.calibrate({"red": [COLOR_BGR["red"]]})
    calibration = ColorClassifier.calibrate({name: [color] for name, color in COLOR_BGR.items()})
    classifier = ColorClassifier(calibration)
    for name, color in COLOR_BGR.items():
        assert classifier.classify(color) == name


@pytest.mark.parametrize("flashed", [False, True])
def test_camera_requires_three_consistent_frames(flashed):
    from rescue.vision.camera import Camera
    image = smiley("stable")
    frames = iter([image, np.full_like(image, 255) if flashed else image, image])
    camera = Camera.__new__(Camera)
    camera.read = lambda: next(frames)
    detections = asyncio.run(camera.detections(VictimDetector(), 110))
    assert len(detections) == (0 if flashed else 1)
    if detections:
        assert detections[0].distance_mm == 110


@pytest.mark.parametrize("size", [96, 160, 320])
@pytest.mark.parametrize("health", ["harmed", "stable", "unharmed"])
def test_smiley_scale(size, health):
    image = cv2.resize(smiley(health, 45), (size, size))
    detections = VictimDetector().detect(image)
    assert len(detections) == 1
    assert detections[0].health == health


def test_delivered_dataset_matches_manifest():
    directory = Path(__file__).resolve().parents[2] / "sim" / "vision-fixtures"
    records = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))["samples"]
    assert len(records) == 53
    for record in records:
        image = cv2.imread(str(directory / record["file"]))
        assert image is not None, record["file"]
        detections = VictimDetector().detect(image)
        assert len(detections) == (0 if record["health"] is None else 1), record["file"]
        if detections:
            assert detections[0].health == record["health"], record["file"]
