from __future__ import annotations

from .world_map import Heading, Position, Wall, WorldMap


class AmbiguousHeadingError(RuntimeError):
    pass


def heading_candidates(world: WorldMap, checkpoint: Position, observed: list[int]) -> set[Heading]:
    if len(observed) != 4:
        raise ValueError("Four relative sides required (unknown sides = -1)")
    known = world.cell(checkpoint).walls
    candidates = set()
    for rotation in Heading:
        compatible = all(observed[side] == Wall.UNKNOWN or known[(side + int(rotation)) % 4] == Wall.UNKNOWN or
                         observed[side] == known[(side + int(rotation)) % 4] for side in range(4))
        if compatible:
            candidates.add(rotation)
    return candidates


def safe_disambiguation(world: WorldMap, position: Position, candidates: set[Heading]) -> int | None:
    if not candidates:
        return None
    for relative in range(4):
        safe = True
        for hypothesis in candidates:
            direction = hypothesis.turn(relative)
            target = world.destination(position, direction)
            if (world.cell(position).walls[int(direction)] != Wall.OPEN or not world.contains(target) or
                    not world.cell(target).visited or world.cell(target).floor.name in ("BLACK", "BLUE") or
                    world.cell(target).obstacle or world.cell(target).unverified):
                safe = False
                break
        if safe:
            return relative
    return None


def observed_walls(tof: list[int], threshold_mm: int) -> list[int]:
    return [Wall.UNKNOWN if distance <= 0 else Wall.WALL if distance < threshold_mm else Wall.OPEN for distance in tof]
