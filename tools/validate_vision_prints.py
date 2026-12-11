"""Validate VictimDetector on real printed victim photos and select LAB/confidence thresholds."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "raspberry" / "src"))
from rescue.vision.colors import ColorClassifier
from rescue.vision.detector import VictimDetector


def calibrate_from_patches(patch_dir: Path) -> dict | None:
    """Build LAB calibration from <color>.png swatches if all five colors exist."""
    colors = ("black", "red", "yellow", "green", "blue")
    samples: dict[str, list] = {}
    for name in colors:
        path = patch_dir / f"{name}.png"
        if not path.exists():
            return None
        img = cv2.imread(str(path))
        if img is None:
            raise ValueError(f"Cannot read swatch: {path}")
        h, w = img.shape[:2]
        crop = img[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].reshape(-1, 3)
        samples[name] = [np.median(crop, axis=0)]
    return ColorClassifier.calibrate(samples)


def evaluate_dataset(dataset_dir: Path, calibration: dict | None, thresholds: list[float]) -> None:
    """Evaluate recall and false-positive rate against manifest.json."""
    manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
    records = manifest["samples"]
    for threshold in thresholds:
        detector = VictimDetector(confidence_threshold=threshold, calibration=calibration)
        tp = fn = fp = tn = 0
        for rec in records:
            img = cv2.imread(str(dataset_dir / rec["file"]))
            if img is None:
                raise FileNotFoundError(rec["file"])
            dets = detector.detect(img)
            expected = rec.get("health")
            if expected is None:
                if dets:
                    fp += 1
                else:
                    tn += 1
            else:
                matched = any(d.health == expected for d in dets)
                if matched:
                    tp += 1
                else:
                    fn += 1
        recall = tp / max(1, tp + fn)
        fpr = fp / max(1, fp + tn)
        print(
            f"threshold={threshold:.2f} | TP={tp} FN={fn} FP={fp} TN={tn} | "
            f"recall={recall:.3f} fpr={fpr:.3f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate vision on real printed victim photos")
    parser.add_argument("--dataset", type=Path, required=True, help="Directory with manifest.json + images")
    parser.add_argument("--swatches", type=Path, help="Optional directory with black/red/yellow/green/blue.png")
    args = parser.parse_args()
    calibration = calibrate_from_patches(args.swatches) if args.swatches else None
    if calibration:
        print("Calibrated LAB references:", json.dumps(calibration, indent=2))
    evaluate_dataset(args.dataset, calibration, [0.60, 0.70, 0.75, 0.80, 0.85])


if __name__ == "__main__":
    main()
