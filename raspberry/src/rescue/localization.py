"""Post-LoP wall matching, safe heading disambiguation, and ToF median filtering."""
from __future__ import annotations

from .world_map import Heading, Position, Wall, WorldMap


class AmbiguousHeadingError(RuntimeError):
    pass


def heading_candidates(
    world: WorldMap,
    checkpoint: Position,
    observed: list[int],
    allow_unknown: bool = True,
) -> set[Heading]:
    """Return candidate headings at `checkpoint` consistent with `observed` walls.

    Rettifica 7: when `allow_unknown=True`, an UNKNOWN wall on the map can match
    any observation, which may create false ambiguity on incomplete maps. If at
    least one rotation matches with *strictly* confirmed walls (no UNKNOWN
    wildcard needed), we prefer the rotation(s) with the most confirmed matches.
    """
    if len(observed) != 4:
        raise ValueError("Four relative sides required (unknown sides = -1)")
    known = world.cell(checkpoint).walls
    strict_candidates: set[Heading] = set()
    permissive_candidates: set[Heading] = set()
    for rotation in Heading:
        strict_ok = True
        perm_ok = True
        for side in range(4):
            obs = observed[side]
            k = known[(side + int(rotation)) % 4]
            if obs == Wall.UNKNOWN:
                continue
            if k == Wall.UNKNOWN:
                strict_ok = False
            elif obs != k:
                strict_ok = False
                perm_ok = False
                break
        if strict_ok:
            strict_candidates.add(rotation)
        if perm_ok:
            permissive_candidates.add(rotation)
    if strict_candidates:
        return strict_candidates
    return permissive_candidates if allow_unknown else set()


def safe_disambiguation(world: WorldMap, position: Position, candidates: set[Heading]) -> int | None:
    if not candidates:
        return None
    for relative in range(4):
        safe = True
        for hypothesis in candidates:
            direction = hypothesis.turn(relative)
            target = world.destination(position, direction)
            if (world.cell(position).walls[int(direction)] != Wall.OPEN or not world.contains(target) or
                    target.z != position.z or
                    not world.cell(target).visited or world.cell(target).floor.name in ("BLACK", "BLUE") or
                    world.cell(target).obstacle or world.cell(target).unverified or
                    world.cell(target).ramp or world.cell(target).stairs):
                safe = False
                break
        if safe:
            return relative
    return None


def wall_thresholds(config: dict) -> list[int]:
    """Per-side wall thresholds [front, right, rear, left] in mm.

    Derived from config["geometry"] with the same formulas as firmware/include/config.h:
    a wall belongs to the current tile when it is nearer than the centred reading + half a tile.
    Falls back to safety.wall_threshold_mm (int or list of four) when no geometry is given.
    """
    geometry = config.get("geometry")
    if geometry:
        tile = int(geometry["tile_mm"])
        front = tile - int(geometry["front_tof_offset_mm"])
        side = tile - int(geometry["side_tof_span_mm"]) // 2
        return [front, side, front, side]
    value = config.get("safety", {}).get("wall_threshold_mm", 200)
    return [int(v) for v in value] if isinstance(value, (list, tuple)) else [int(value)] * 4


def observed_walls(tof: list[int], threshold_mm) -> list[int]:
    """Classify each side as WALL/OPEN, or UNKNOWN when the reading is missing (-1)."""
    thresholds = list(threshold_mm) if isinstance(threshold_mm, (list, tuple)) else [threshold_mm] * len(tof)
    return [
        Wall.UNKNOWN if distance <= 0 else Wall.WALL if distance < limit else Wall.OPEN
        for distance, limit in zip(tof, thresholds)
    ]


def median_tof(samples: list[list[int]]) -> list[int]:
    """Compute per-channel median across multiple ToF readings, ignoring <= 0."""
    result = []
    for side in range(4):
        valid = sorted(s[side] for s in samples if len(s) == 4 and s[side] > 0)
        result.append(valid[len(valid) // 2] if valid else -1)
    return result
