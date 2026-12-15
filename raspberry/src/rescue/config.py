"""YAML configuration loader and pre-run hardware validation guards."""
from __future__ import annotations

from pathlib import Path
import yaml


def load_config(path: str | Path, simulation: bool = False) -> dict:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Configuration must be a mapping")
    if simulation:
        defaults = config["map"]["simulation_default"]
        config["map"].update(max_w=defaults["width"], max_h=defaults["height"], max_levels=defaults["levels"])
        config["runtime"]["seconds_per_tile"] = config["runtime"]["simulation_seconds_per_tile"]
        config["runtime"]["seconds_per_turn"] = config["runtime"]["simulation_seconds_per_turn"]
        # Same convention as the robot: dispenser 0 = left, 1 = right; relative side 1 = right, 3 = left.
        config["dispenser"].update(capacity=8, sides=[0, 1], camera_sides={0: 0, 1: 1, 2: 0, 3: 0})
    return config


def unresolved(config, prefix="") -> list[str]:
    if isinstance(config, dict):
        return [item for key, value in config.items() for item in unresolved(value, f"{prefix}.{key}".strip("."))]
    if isinstance(config, list):
        return [item for index, value in enumerate(config) for item in unresolved(value, f"{prefix}[{index}]" )]
    return [prefix] if isinstance(config, str) and config.startswith("TODO_") else []


def validate_for_hardware(config: dict) -> None:
    missing = unresolved(config)
    if missing:
        raise ValueError("Unverified hardware configuration: " + ", ".join(missing))
    if not config["hardware"]["pi_power_separate"]:
        raise ValueError("Separate Raspberry Pi power is required")
    sides = set(config["dispenser"]["sides"])
    if not sides <= {0, 1} or not set(config["dispenser"]["camera_sides"].values()) <= sides:
        raise ValueError("Dispenser sides must be 0 (left) / 1 (right) and cover every camera")
    for camera in config["vision"]["cameras"]:
        if camera["side"] not in config["dispenser"]["camera_sides"]:
            raise ValueError(f"Camera side {camera['side']} has no dispenser mapping")
    # Speeds and the black-tile reverse speed are measured on the Mega (calibration bench stage):
    # the controller waits for telemetry status bit1 before any motion, so nothing to check here.
