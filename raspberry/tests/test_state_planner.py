import json
import struct
import time

import pytest

from rescue.exploration import Planner
from rescue.localization import heading_candidates, safe_disambiguation
from rescue.persistence import Persistence
from rescue.run_state import RunPhase, RunState
from rescue.scoring import Scoring, blue_points, cognitive_health, kit_points
from rescue.world_map import Floor, Heading, Pose, Position, Victim, Wall, WorldMap


def make_run(tmp_path):
    world = WorldMap(4, 4, 2)
    world.visit(Position(1, 1), Floor.NORMAL)
    return RunState(world, Pose(Position(1, 1)), Persistence(tmp_path), 8)


def test_map_round_trip_and_levels():
    world = WorldMap(4, 4, 2)
    source, target = Position(1, 1, 0), Position(2, 1, 1)
    world.visit(source, Floor.SILVER)
    world.visit(target, Floor.NORMAL)
    world.connect_levels(source, Heading.EAST, target)
    world.mark_traversed(source, Heading.EAST, target)
    world.cell(target).victims["N"] = Victim("smiley", "stable", 0)
    restored = WorldMap.from_dict(json.loads(json.dumps(world.to_dict())))
    assert restored.to_dict() == world.to_dict()
    path = Planner(restored).shortest_path(target, source, Heading.WEST, True)
    assert path[1] == [(Heading.WEST, source)]
    restored.cell(source).floor = Floor.BLACK
    assert Planner(restored).shortest_path(target, source) is None


def test_atomic_integrity_and_corruption(tmp_path):
    store = Persistence(tmp_path)
    store.save({"value": 1})
    store.save({"value": 2})
    assert store.load() == {"value": 2}
    assert not list(tmp_path.glob("*.tmp"))
    path = tmp_path / "live.json"
    data = json.loads(path.read_text())
    data["state"]["value"] = 3
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        store.load()


def test_lop_keeps_full_map_time_inventory_and_ledger(tmp_path):
    run = make_run(tmp_path)
    run.arm(time.monotonic() - 50)
    run.button()
    assert run.boot(1)
    run.pose.heading = Heading.NORTH
    run.restore_ready()
    run.button()
    run.visit(Position(2, 1), Floor.SILVER)
    run.visit(Position(3, 1), Floor.BLUE)
    run.kits_remaining = 3
    Scoring(run).identify("a", "smiley", "harmed", None)
    assert run.boot(2)
    assert run.pose.position == Position(2, 1)
    assert run.pose.heading is None
    assert run.world.cell(Position(3, 1)).unverified
    assert run.kits_remaining == 3 and run.elapsed >= 50
    assert "a" in run.ledger["victims"]
    assert run.phase == RunPhase.LOP_WAIT
    assert not run.boot(2)
    restored = RunState.load(run.store)
    assert restored.world.to_dict() == run.world.to_dict()
    assert restored.ledger == run.ledger
    header = struct.unpack("<4sHHBBhhhHH", run.restore_stream()[:20])
    assert header[0] == b"RSM1" and header[4] == 255
    assert "2,1,0" in run.store.load("checkpoint")["ledger"]["checkpoints"]


def test_intent_recovery_does_not_redeploy(tmp_path):
    run = make_run(tmp_path)
    run.arm()
    run.button()
    run.world.cell(run.pose.position).victims["a"] = Victim("smiley", "harmed", 0, deployment_uncertain=True)
    run.kits_remaining -= 1
    run.begin_intent({"action": "deploy", "reserved": 1})
    resumed = RunState.load(run.store)
    assert resumed.phase == RunPhase.LOP_WAIT and resumed.pose.heading is None
    assert resumed.kits_remaining == 7
    assert resumed.world.cell(Position(1, 1)).victims["a"].deployment_uncertain


def test_scoring_and_deduplication(tmp_path):
    run = make_run(tmp_path)
    score = Scoring(run)
    assert cognitive_health(["yellow", "blue", "red", "black", "green"]) == "unharmed"
    assert cognitive_health(["blue"] * 5) is None
    assert cognitive_health(["green", "green", "yellow", "yellow", "yellow"]) == "harmed"
    assert [blue_points(i) for i in range(6)] == [0, 30, 20, 10, 0, 0]
    assert kit_points("harmed", 2) == 30 and kit_points("stable", 2) == 10
    assert kit_points("harmed", 2, False) == 0
    assert score.identify("v", "cognitive", "harmed", True)
    assert not score.identify("v", "cognitive", "harmed", True)
    score.deployed("v", 2)
    score.deployed("v", 2)
    score.blue_visit("b")
    score.unique("checkpoints", "c")
    score.unique("checkpoints", "c")
    score.unique("ramps", "r")
    score.unique("stairs", "s")
    run.ledger["exit"] = True
    result = score.estimate()
    assert result == {"base": 120, "reliability": 40, "exit_bonus": 30, "total": 190, "classification_provisional": False}
    run.lop_count = 10
    run.ledger["misidentifications"] = 100
    assert score.estimate()["total"] == 0


def test_heading_unique_and_symmetric_stop():
    world = WorldMap(3, 3)
    position = Position(1, 1)
    world.cell(position).walls = [1, 0, 0, 0]
    assert heading_candidates(world, position, [0, 1, 0, 0]) == {Heading.WEST}
    world.cell(position).walls = [1, 0, 1, 0]
    hypotheses = heading_candidates(world, position, [1, 0, 1, 0])
    assert hypotheses == {Heading.NORTH, Heading.SOUTH}
    assert safe_disambiguation(world, position, hypotheses) is None


def test_return_reserve_and_black_exclusion():
    world = WorldMap(3, 1, 1)
    for x in range(3):
        world.visit(Position(x, 0), Floor.NORMAL)
    for x in range(2):
        world.observe_wall(Position(x, 0), Heading.EAST, Wall.OPEN)
        world.mark_traversed(Position(x, 0), Heading.EAST, Position(x + 1, 0))
    planner = Planner(world, safety_seconds=20)
    assert planner.return_reserve(Position(2, 0), Position(0, 0), Heading.WEST) == pytest.approx(30.4)
    world.cell(Position(1, 0)).floor = Floor.BLACK
    assert planner.return_reserve(Position(2, 0), Position(0, 0)) == float("inf")


def test_return_never_uses_an_untraversed_opening():
    world = WorldMap(2, 1, 1)
    first, second = Position(0, 0), Position(1, 0)
    world.visit(first, Floor.NORMAL)
    world.visit(second, Floor.NORMAL)
    world.observe_wall(first, Heading.EAST, Wall.OPEN)
    planner = Planner(world)
    assert planner.shortest_path(first, second, for_return=True) is None
    world.mark_traversed(first, Heading.EAST, second)
    assert planner.shortest_path(first, second, for_return=True)[1] == [(Heading.EAST, second)]


def test_wall_followers_classify_outer_ring_and_floating_center():
    world = WorldMap(3, 3, 1)
    for y in range(3):
        for x in range(3):
            position = Position(x, y)
            world.visit(position, Floor.NORMAL)
            world.cell(position).walls = [Wall.WALL] * 4
    for position in list(world.cells):
        for direction in (Heading.EAST, Heading.SOUTH):
            target = position.neighbor(direction)
            if world.contains(target):
                world.mark_traversed(position, direction, target)
    planner = Planner(world)
    result = planner.classification(Position(0, 0))
    assert result[Position(1, 1)] is True
    assert all(result[position] is False for position in world.cells if position != Position(1, 1))
    world.traversed.remove((Position(1, 0), int(Heading.SOUTH)))
    assert all(value is None for value in planner.classification(Position(0, 0)).values())


def test_victim_classification_updates_without_reidentification(tmp_path):
    run = make_run(tmp_path)
    score = Scoring(run)
    identity = "1,1,0:0"
    assert score.identify(identity, "smiley", "unharmed", None)
    score.reclassify({Position(1, 1): True})
    assert score.estimate()["base"] == 15
    assert not score.estimate()["classification_provisional"]
    assert not score.identify(identity, "smiley", "unharmed", True)
    score.reclassify({Position(1, 1): None})
    assert score.estimate()["classification_provisional"]
    assert len(run.ledger["victims"]) == 1
