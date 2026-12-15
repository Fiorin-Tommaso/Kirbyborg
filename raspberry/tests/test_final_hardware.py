"""Tests for the final hardware layout: per-side wall thresholds, no rear ToF, Mega status flags."""
import asyncio
import copy
import struct
from pathlib import Path

import pytest

from rescue.config import load_config, validate_for_hardware
from rescue.localization import heading_candidates, observed_walls, wall_thresholds
from rescue.protocol_gen import MessageType
from rescue.simulator import STATUS_VIRTUAL_READY, VirtualMega, generate_maze, transport_pair
from rescue.serial_link import SerialLink
from rescue.world_map import Heading, Position, Wall, WorldMap

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


def test_wall_thresholds_follow_firmware_geometry():
    config = load_config(CONFIG)
    # Same formulas as firmware/include/config.h: front 280-85=195, sides 280-75=205.
    assert wall_thresholds(config) == [195, 205, 195, 205]
    legacy = {"safety": {"wall_threshold_mm": 180}}
    assert wall_thresholds(legacy) == [180] * 4
    assert wall_thresholds({"safety": {"wall_threshold_mm": [1, 2, 3, 4]}}) == [1, 2, 3, 4]


def test_observed_walls_rear_unknown_without_rear_tof():
    walls = observed_walls([60, 70, -1, 400], [195, 205, 195, 205])
    assert walls == [Wall.WALL, Wall.WALL, Wall.UNKNOWN, Wall.OPEN]
    assert observed_walls([100, 300], 200) == [Wall.WALL, Wall.OPEN]


def test_heading_candidates_tolerate_missing_rear():
    world = WorldMap(3, 3, 1)
    position = Position(1, 1, 0)
    cell = world.cell(position)
    cell.walls = [Wall.WALL, Wall.OPEN, Wall.OPEN, Wall.OPEN]
    # Robot faces north with the rear unknown: only the heading with the wall in front fits.
    assert heading_candidates(world, position, [Wall.WALL, Wall.OPEN, Wall.UNKNOWN, Wall.OPEN]) == {Heading.NORTH}


def test_hardware_validation_blocks_todo_and_bad_dispenser_mapping():
    config = load_config(CONFIG)
    with pytest.raises(ValueError, match=r"vision\.cameras\[0\]\.device"):
        validate_for_hardware(config)
    ready = copy.deepcopy(config)
    for camera, path in zip(ready["vision"]["cameras"], ["/dev/v4l/by-path/a", "/dev/v4l/by-path/b"]):
        camera["device"] = path
    validate_for_hardware(ready)
    broken = copy.deepcopy(ready)
    broken["dispenser"]["camera_sides"] = {1: 1}
    with pytest.raises(ValueError, match="Camera side 3"):
        validate_for_hardware(broken)
    broken = copy.deepcopy(ready)
    broken["dispenser"]["sides"] = [0]
    with pytest.raises(ValueError, match="Dispenser sides"):
        validate_for_hardware(broken)


def test_simulator_reports_no_rear_tof_and_ready_status():
    async def scenario():
        field, start = generate_maze(3, 3)
        first, second = transport_pair()
        mega = VirtualMega(second, field, start)
        link = SerialLink(first)
        telemetry = asyncio.Queue()
        link.on(MessageType.TELEMETRY, telemetry.put_nowait)
        task = asyncio.create_task(mega.run())
        await link.start()
        try:
            frame = await asyncio.wait_for(telemetry.get(), 2)
        finally:
            await link.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await second.close()
        values = struct.unpack("<4hhhhBHBHBBBB4H", frame.payload)
        return values

    values = asyncio.run(scenario())
    assert values[2] == -1
    assert values[14] == STATUS_VIRTUAL_READY
    assert values[14] & 0x02 and values[14] & 0x04


def test_competition_map_fits_mega_safety_mirror():
    config = load_config(CONFIG)
    size = config["map"]
    world = WorldMap(size["max_w"], size["max_h"], size["max_levels"])
    from rescue.world_map import Pose
    world.safety_envelope(Pose(Position(size["max_w"] // 2, size["max_h"] // 2, 0), Heading.NORTH), 12, b"")
