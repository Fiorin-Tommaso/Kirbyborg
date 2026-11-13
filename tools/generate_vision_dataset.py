import argparse
import json
from pathlib import Path

import cv2

from rescue.vision.synthetic import cognitive_target, smiley

parser = argparse.ArgumentParser(description="Generate reproducible synthetic fixtures, not real-camera accuracy measurements")
parser.add_argument("--output", type=Path, required=True)
arguments = parser.parse_args()
if arguments.output.exists():
    parser.error("Choose a new output directory; datasets are not overwritten")
arguments.output.mkdir(parents=True)
records = []
for health in ["harmed", "stable", "unharmed"]:
    for rotation in [0, 45, 90, 135, 180, 225, 270, 315]:
        for brightness in [0.7, 1.0]:
            name = f"smiley-{health}-{rotation}-{brightness}.png"
            image = smiley(health, rotation, brightness=brightness, noise=2, seed=17)
            if not cv2.imwrite(str(arguments.output / name), image):
                raise OSError("Image write failed")
            records.append({"file": name, "kind": "smiley", "health": health, "rotation": rotation, "brightness": brightness, "seed": 17})
for index, (colors, health) in enumerate([
    (["yellow", "blue", "red", "black", "green"], "unharmed"),
    (["green", "yellow", "yellow", "yellow", "yellow"], "stable"),
    (["yellow", "yellow", "yellow", "yellow", "blue"], "harmed"),
    (["blue"] * 5, None), (["magenta"] * 5, None),
]):
    name = f"cognitive-{index}.png"
    if not cv2.imwrite(str(arguments.output / name), cognitive_target(colors, noise=2, seed=17)):
        raise OSError("Image write failed")
    records.append({"file": name, "kind": "cognitive", "health": health, "colors": colors, "seed": 17})
(arguments.output / "manifest.json").write_text(json.dumps({"synthetic": True, "samples": records}, indent=2), encoding="utf-8")
print(f"Generated {len(records)} synthetic fixtures")
