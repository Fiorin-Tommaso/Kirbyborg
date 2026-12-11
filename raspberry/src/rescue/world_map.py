"""Multi-level 3D maze grid representation, wall observations, and safety bitmap encoding."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import IntEnum
import struct


class Heading(IntEnum):
    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3

    def turn(self, quarters: int) -> Heading:
        return Heading((int(self) + quarters) % 4)


class Wall(IntEnum):
    UNKNOWN = -1
    OPEN = 0
    WALL = 1


class Floor(IntEnum):
    NORMAL = 0
    BLACK = 1
    SILVER = 2
    BLUE = 3
    RED = 4
    UNKNOWN = 5


@dataclass(frozen=True, order=True)
class Position:
    x: int
    y: int
    z: int = 0

    def neighbor(self, heading: Heading) -> Position:
        dx, dy = [(0, -1), (1, 0), (0, 1), (-1, 0)][int(heading)]
        return Position(self.x + dx, self.y + dy, self.z)

    def key(self) -> str:
        return f"{self.x},{self.y},{self.z}"

    @classmethod
    def parse(cls, key: str) -> Position:
        return cls(*map(int, key.split(",")))


@dataclass
class Pose:
    position: Position
    heading: Heading | None = Heading.NORTH

    def to_dict(self) -> dict:
        return {"position": asdict(self.position), "heading": None if self.heading is None else int(self.heading)}

    @classmethod
    def from_dict(cls, data: dict) -> Pose:
        return cls(Position(**data["position"]), None if data["heading"] is None else Heading(data["heading"]))


@dataclass
class Victim:
    kind: str
    health: str
    side: int
    confidence: float = 1.0
    identified: bool = False
    kits_delivered: int = 0
    deployment_uncertain: bool = False


@dataclass
class Cell:
    walls: list[int] = field(default_factory=lambda: [-1] * 4)
    floor: Floor = Floor.UNKNOWN
    visited: bool = False
    checkpoint: bool = False
    speedbump: bool = False
    ramp: bool = False
    stairs: bool = False
    obstacle: bool = False
    in_dangerous_zone: bool = False
    blue_visit_count: int = 0
    victims: dict[str, Victim] = field(default_factory=dict)
    confidence: float = 0.0
    unverified: bool = False
    discovery_revision: int = 0

    def to_dict(self) -> dict:
        result = asdict(self)
        result["floor"] = int(self.floor)
        return result

    @classmethod
    def from_dict(cls, data: dict) -> Cell:
        data = dict(data)
        data["floor"] = Floor(data["floor"])
        data["victims"] = {key: Victim(**value) for key, value in data.get("victims", {}).items()}
        return cls(**data)


class WorldMap:
    def __init__(self, width: int = 16, height: int = 16, levels: int = 3):
        if min(width, height, levels) <= 0:
            raise ValueError("Positive map dimensions required")
        self.width, self.height, self.levels = width, height, levels
        self.cells: dict[Position, Cell] = {}
        self.transitions: dict[tuple[Position, int], Position] = {}
        self.traversed: set[tuple[Position, int]] = set()
        self.revision = 0

    def contains(self, position: Position) -> bool:
        return 0 <= position.x < self.width and 0 <= position.y < self.height and 0 <= position.z < self.levels

    def cell(self, position: Position) -> Cell:
        if not self.contains(position):
            raise ValueError(f"Map position outside bounds: {position}")
        return self.cells.setdefault(position, Cell())

    def destination(self, position: Position, heading: Heading) -> Position:
        return self.transitions.get((position, int(heading)), position.neighbor(heading))

    def observe_wall(self, position: Position, heading: Heading, wall: Wall) -> None:
        self.cell(position).walls[int(heading)] = int(wall)
        target = self.destination(position, heading)
        if self.contains(target):
            target_cell = self.cell(target)
            opposite = int(heading.turn(2))
            if not target_cell.visited or target_cell.walls[opposite] in (Wall.UNKNOWN, int(wall)):
                target_cell.walls[opposite] = int(wall)
        self.revision += 1
        self.cell(position).discovery_revision = self.revision

    def connect_levels(self, source: Position, heading: Heading, target: Position) -> None:
        if not self.contains(source) or not self.contains(target) or source.z == target.z:
            raise ValueError("Invalid level transition")
        self.transitions[(source, int(heading))] = target
        self.transitions[(target, int(heading.turn(2)))] = source
        self.observe_wall(source, heading, Wall.OPEN)

    def mark_traversed(self, source: Position, heading: Heading, target: Position) -> None:
        self.traversed.add((source, int(heading)))
        self.traversed.add((target, int(heading.turn(2))))
        self.cell(source).walls[int(heading)] = Wall.OPEN
        self.cell(target).walls[int(heading.turn(2))] = Wall.OPEN

    def neighbors(self, position: Position, include_unvisited: bool = True):
        cell = self.cell(position)
        if cell.floor == Floor.BLACK or cell.obstacle:
            return
        for heading in Heading:
            target = self.destination(position, heading)
            if cell.walls[int(heading)] != Wall.OPEN or not self.contains(target):
                continue
            target_cell = self.cell(target)
            if (
                target_cell.floor != Floor.BLACK
                and not target_cell.obstacle
                and (include_unvisited or target_cell.visited)
            ):
                yield heading, target

    def visit(self, position: Position, floor: Floor) -> Cell:
        cell = self.cell(position)
        cell.floor = floor
        cell.visited = True
        cell.unverified = False
        cell.confidence = 1.0
        cell.checkpoint = floor == Floor.SILVER
        if floor == Floor.BLUE:
            cell.blue_visit_count += 1
        self.revision += 1
        cell.discovery_revision = self.revision
        return cell

    def mark_post_checkpoint_unverified(self, revision: int) -> None:
        for cell in self.cells.values():
            if cell.discovery_revision > revision:
                cell.unverified = True
                cell.confidence = min(cell.confidence, 0.5)

    def to_dict(self) -> dict:
        return {
            "width": self.width, "height": self.height, "levels": self.levels, "revision": self.revision,
            "cells": {p.key(): c.to_dict() for p, c in self.cells.items()},
            "transitions": [
                {"source": p.key(), "heading": h, "target": t.key()}
                for (p, h), t in self.transitions.items()
            ],
            "traversed": [{"source": p.key(), "heading": h} for p, h in sorted(self.traversed)],
        }

    @classmethod
    def from_dict(cls, data: dict) -> WorldMap:
        result = cls(data["width"], data["height"], data["levels"])
        result.revision = data["revision"]
        result.cells = {Position.parse(p): Cell.from_dict(c) for p, c in data["cells"].items()}
        for t in data.get("transitions", []):
            result.transitions[(Position.parse(t["source"]), t["heading"])] = Position.parse(t["target"])
        result.traversed = {(Position.parse(t["source"]), t["heading"]) for t in data.get("traversed", [])}
        return result

    def safety_envelope(self, pose: Pose, kits: int, complete_state: bytes) -> bytes:
        count = self.width * self.height * self.levels
        bitmap = bytearray((count + 3) // 4)
        if len(bitmap) > 512:
            raise ValueError("Safety mirror exceeds Mega SRAM budget (2048 cells)")
        for p, cell in self.cells.items():
            index = (p.z * self.height + p.y) * self.width + p.x
            value = 2 if cell.floor == Floor.BLACK else 3 if cell.floor == Floor.BLUE else 1 if cell.visited else 0
            bitmap[index // 4] |= value << (2 * (index % 4))
        heading_byte = 255 if pose.heading is None else int(pose.heading)
        header = struct.pack(
            "<4sHHBBhhhHH", b"RSM1", self.width, self.height, self.levels,
            heading_byte, pose.position.x, pose.position.y, pose.position.z, kits, len(bitmap),
        )
        stream = header + bitmap + complete_state
        if len(stream) > 60000:
            raise ValueError("Restore exceeds configured stream limit")
        return stream
