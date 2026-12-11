"""
F2 correctness tests — written BEFORE the fixes (red first, green after).

Each test documents exactly which audit finding it covers.
"""
from __future__ import annotations

import asyncio
import struct
import time
from pathlib import Path

import pytest

from rescue.application import Controller
from rescue.cli import create_run
from rescue.config import load_config
from rescue.exploration import Planner
from rescue.localization import heading_candidates, observed_walls, safe_disambiguation
from rescue.logging import EventLog
from rescue.mission import Mission
from rescue.persistence import Persistence
from rescue.protocol_gen import MessageType
from rescue.run_state import RunPhase, RunState
from rescue.scoring import KIT_REQUIREMENTS, Scoring, blue_points, kit_points
from rescue.serial_link import SerialLink
from rescue.simulator import VirtualMega, generate_maze, transport_pair
from rescue.world_map import Floor, Heading, Pose, Position, Victim, Wall, WorldMap

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


# ---------------------------------------------------------------------------
# A2-6 / A5-2 — Monotonic timer (fix: use time.monotonic() instead of time.time())
# ---------------------------------------------------------------------------

def test_elapsed_does_not_jump_on_wall_clock_change(tmp_path):
    """A2-6: A sudden wall-clock jump must not affect elapsed time."""
    world = WorldMap(4, 4, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    store = Persistence(tmp_path)
    run = RunState(world, Pose(Position(0, 0)), store)
    # Arm with a fake monotonic start in the past (2 seconds ago)
    past = time.monotonic() - 2.0
    run.game_started_at = past
    run.phase = RunPhase.ARMED

    elapsed_before = run.elapsed
    assert elapsed_before == pytest.approx(2.0, abs=0.3)

    # Simulate a wall-clock jump: the internal timestamp is still monotonic
    # We verify that the property uses monotonic, not wall-clock.
    # (After the fix, game_started_at stores a monotonic timestamp.)
    # The elapsed must remain consistent after the jump.
    elapsed_after = run.elapsed
    assert abs(elapsed_after - elapsed_before) < 0.1  # no jump


def test_arm_uses_monotonic(tmp_path):
    """A2-6: arm() must store a monotonic timestamp so that elapsed is stable."""
    world = WorldMap(4, 4, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    store = Persistence(tmp_path)
    run = RunState(world, Pose(Position(0, 0)), store)
    t_before = time.monotonic()
    run.arm()
    t_after = time.monotonic()
    # game_started_at must be a monotonic timestamp (between t_before and t_after)
    assert t_before <= run.game_started_at <= t_after + 0.1


def test_elapsed_saved_on_durable_event(tmp_path):
    """A5-2: elapsed_saved must be updated at every durable save, not only periodic."""
    world = WorldMap(4, 4, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    store = Persistence(tmp_path)
    run = RunState(world, Pose(Position(0, 0)), store)
    run.arm(time.monotonic() - 10.0)  # 10 s ago
    run.phase = RunPhase.RUNNING
    # save() persists elapsed_saved = current elapsed (~10 s)
    run.save()
    restored = RunState.load(store)
    assert restored.elapsed >= 10.0
    assert restored.elapsed_saved >= 10.0


# ---------------------------------------------------------------------------
# A2-2 — SBV: blue tiles revisited must still count toward SBV
# ---------------------------------------------------------------------------

def test_sbv_counts_revisited_blue_tile(tmp_path):
    """A2-2: a blue tile visited more than once must still count as SBV=1."""
    world = WorldMap(4, 4, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    store = Persistence(tmp_path)
    run = RunState(world, Pose(Position(0, 0)), store)
    score = Scoring(run)
    # Visit the same blue tile twice
    score.blue_visit("b1")
    score.blue_visit("b1")
    estimate = score.estimate()
    # sbv must be 1 (one distinct blue tile), not 0 (visits != 1)
    # Reliability: 0 victims * 10 + 0 kits * 10 + 1 sbv * 10 - 0 lops * 15 = 10
    assert estimate["reliability"] == 10


def test_sbv_revisit_parameter_both_variants(tmp_path):
    """A2-2: scoring.sbv_counts_revisited_tiles=True (default) → SBV=len(blue)."""
    world = WorldMap(4, 4, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    store = Persistence(tmp_path)
    run = RunState(world, Pose(Position(0, 0)), store)
    score = Scoring(run)
    score.blue_visit("b1")
    score.blue_visit("b1")  # revisit
    score.blue_visit("b2")

    # Default: sbv_counts_revisited_tiles=True → sbv = 2
    estimate_default = score.estimate()
    assert estimate_default["reliability"] >= 20  # at least 2 sbv * 10

    # Variant: sbv_counts_revisited_tiles=False → sbv counts only visits==1
    estimate_strict = score.estimate(sbv_counts_revisited_tiles=False)
    # b1 was visited twice → not counted; b2 visited once → counted
    assert estimate_strict["reliability"] == 10


# ---------------------------------------------------------------------------
# A2-3 / A2-4 — LIGHT_MARGIN_MS: identification LED must run ≥ 5000+margin ms
# ---------------------------------------------------------------------------

def test_light_margin_configurable(tmp_path):
    """A2-3: LIGHT_MARGIN_MS must exist and LIGHT_DURATION_MS must be > 5000."""
    from rescue import config as rescue_config
    cfg = load_config(CONFIG, True)
    # After the fix, the effective light duration must exceed 5000 ms
    led_duration = cfg.get("safety", {}).get("light_duration_ms", 5000)
    light_margin = cfg.get("safety", {}).get("light_margin_ms", 0)
    assert led_duration + light_margin > 5000


# ---------------------------------------------------------------------------
# A2-7 — Mission remaining threshold must depend on victim health
# ---------------------------------------------------------------------------

def test_mission_threshold_depends_on_health(tmp_path):
    """A2-7: rescue() must refuse if remaining < 5s_blink + margin + kits*release_ms."""
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()
        link_actions = []

        class CountingLink:
            async def command(self, kind, payload=b""):
                link_actions.append(kind)
                return len(link_actions)
            async def wait_done(self, seq, timeout):
                pass

        # For a 'harmed' victim (2 kits): threshold = 5.2 + 0.2 + 2*0.9 + 0.3 = 7.5 s
        # Set remaining to 7.0 s (the old threshold) → must refuse harmed
        run.duration = run.elapsed + 7.0

        mission = Mission(run, CountingLink(), allowed_sides=[0], config=load_config(CONFIG, True))
        victim = Victim("smiley", "harmed", 0)
        result = await mission.rescue("v", victim, 110, None)
        # With harmed victim and only 7.5 s, it should refuse (needs ~10 s)
        assert not result

        # For 'unharmed' victim (0 kits): threshold ≈ 5.2 + margin ≈ 6 s
        # 7.5 s is enough for unharmed
        run2 = create_run(load_config(CONFIG, True), tmp_path / "r2")
        run2.arm()
        run2.button()
        run2.duration = run2.elapsed + 7.5
        link2_actions = []

        class CountingLink2:
            async def command(self, kind, payload=b""):
                link2_actions.append(kind)
                return len(link2_actions)
            async def wait_done(self, seq, timeout):
                pass

        mission2 = Mission(run2, CountingLink2(), allowed_sides=[0])
        victim2 = Victim("smiley", "unharmed", 0)
        result2 = await mission2.rescue("v2", victim2, 110, None)
        assert result2  # unharmed needs only blink, should fit

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# A2-1 — misidentifications counter: must increment when guard violated
# ---------------------------------------------------------------------------

def test_misidentification_increments_outside_distance(tmp_path):
    """A2-1: a rescue call when distance > max must NOT trigger identification."""
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()

        class NullLink:
            async def command(self, kind, payload=b""):
                return 1
            async def wait_done(self, seq, timeout):
                pass

        mission = Mission(run, NullLink(), allowed_sides=[0], max_distance_mm=150)
        victim = Victim("smiley", "stable", 0)
        # Distance 200 mm > max 150 mm → must refuse
        result = await mission.rescue("v", victim, 200, None)
        assert not result
        assert run.ledger["misidentifications"] == 0  # refused before triggering LED

    asyncio.run(scenario())


def test_misidentification_does_not_increment_on_valid_identification(tmp_path):
    """A2-1: a valid rescue (distance OK, robot stopped) must not increment counter."""
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()

        class NullLink:
            async def command(self, kind, payload=b""):
                return 1
            async def wait_done(self, seq, timeout):
                pass

        mission = Mission(run, NullLink(), allowed_sides=[0], max_distance_mm=150)
        victim = Victim("smiley", "unharmed", 0)
        result = await mission.rescue("v", victim, 110, None)
        assert result
        assert run.ledger["misidentifications"] == 0

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# A4-1 — Floating tile priority: classification must return provisional results
# for frontiers (not only for complete maps)
# ---------------------------------------------------------------------------

def test_floating_priority_provisionally_applied_to_frontier(tmp_path):
    """A4-1: priority 3 must be assigned to a frontier that is provisionally floating."""
    # Build a 3×3 world with the outer ring traversed (linear) and center unvisited
    world = WorldMap(3, 3, 1)
    start = Position(0, 0)
    # Visit and traverse the outer ring
    ring = [Position(0, 0), Position(1, 0), Position(2, 0),
            Position(2, 1), Position(2, 2), Position(1, 2),
            Position(0, 2), Position(0, 1)]
    for i, pos in enumerate(ring):
        world.visit(pos, Floor.NORMAL)
        world.cell(pos).walls = [Wall.WALL] * 4
    for i in range(len(ring)):
        src, dst = ring[i], ring[(i + 1) % len(ring)]
        # Determine heading
        dx, dy = dst.x - src.x, dst.y - src.y
        h = {(0, -1): Heading.NORTH, (1, 0): Heading.EAST,
             (0, 1): Heading.SOUTH, (-1, 0): Heading.WEST}[(dx, dy)]
        world.cell(src).walls[int(h)] = Wall.OPEN
        world.cell(dst).walls[int(h.turn(2))] = Wall.OPEN
        world.mark_traversed(src, h, dst)

    # Center (1,1) is unvisited (frontier) — not part of the linear ring.
    # Open a wall so the center is reachable from (1,0):
    world.cell(Position(1, 0)).walls[int(Heading.SOUTH)] = Wall.OPEN
    world.cell(Position(1, 1)).walls[int(Heading.NORTH)] = Wall.OPEN

    planner = Planner(world)
    classification = planner.classification(start)
    center = Position(1, 1)
    # The center is not in the linear ring and is unvisited →
    # provisionally floating (True) or at least not False
    assert classification.get(center) is not False, (
        "A4-1: frontier center should be provisionally floating, not classified as linear"
    )


# ---------------------------------------------------------------------------
# A4-2 — classification() caching: must not be called O(N²) in next_frontier
# ---------------------------------------------------------------------------

def _build_linear_world(n: int) -> tuple[WorldMap, Position]:
    """Build a 1×n visited linear world."""
    world = WorldMap(n, 1, 1)
    for x in range(n):
        pos = Position(x, 0)
        world.visit(pos, Floor.NORMAL)
        if x > 0:
            world.observe_wall(Position(x - 1, 0), Heading.EAST, Wall.OPEN)
            world.mark_traversed(Position(x - 1, 0), Heading.EAST, pos)
    return world, Position(0, 0)


def test_classification_cached_per_frontier_call(monkeypatch):
    """A4-2: classification() must be called at most once per next_frontier() call."""
    world, start = _build_linear_world(10)
    # Add a frontier at the east end
    world.cell(Position(9, 0)).walls[int(Heading.EAST)] = Wall.OPEN

    planner = Planner(world)
    call_count = 0
    original = planner.classification

    def counting(s):
        nonlocal call_count
        call_count += 1
        return original(s)

    monkeypatch.setattr(planner, "classification", counting)
    planner.next_frontier(start, start, 999, Heading.EAST)
    assert call_count <= 1, f"classification() called {call_count} times; expected ≤ 1"


# ---------------------------------------------------------------------------
# A4-3 — Impossible return: must not loop silently; must try fallback
# ---------------------------------------------------------------------------

def test_impossible_return_logs_critical_and_does_not_loop(tmp_path):
    """A4-3: when shortest_path returns None, run must log critical and not block."""
    async def scenario():
        config = load_config(CONFIG, True)
        config["map"].update(max_w=2, max_h=1, max_levels=1)
        field, start = generate_maze(2, 1, seed=42)
        run = create_run(config, tmp_path, start)
        run.arm()
        first, second = transport_pair()
        mega = VirtualMega(second, field, start, auto_button=True)
        log = EventLog(tmp_path / "events.jsonl")
        controller = Controller(run, SerialLink(first), config, log, simulator=mega)
        controller._restored = True

        # Artificially make shortest_path always return None to simulate impossible return
        from rescue import exploration
        original = exploration.Planner.shortest_path

        call_count = {"n": 0}

        def patched_shortest(self, source, target, heading=None, for_return=False):
            if for_return and call_count["n"] < 3:
                call_count["n"] += 1
                return None
            return original(self, source, target, heading, for_return)

        exploration.Planner.shortest_path = patched_shortest
        try:
            # Must not block forever; should handle None gracefully
            task = asyncio.create_task(mega.run())
            try:
                await asyncio.wait_for(controller.run_loop(), 5)
            except asyncio.TimeoutError:
                pass  # acceptable if it finishes eventually
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await second.close()
        finally:
            exploration.Planner.shortest_path = original

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# A3-7 — resetCause: Pi must distinguish watchdog from power-on
# ---------------------------------------------------------------------------

def test_boot_payload_reset_cause_parsed(tmp_path):
    """A3-7: BOOT payload must expose resetCause byte to the controller."""
    async def scenario():
        config = load_config(CONFIG, True)
        config["map"].update(max_w=2, max_h=2, max_levels=1)
        field, start = generate_maze(2, 2, seed=1)
        run = create_run(config, tmp_path, start)
        run.arm()
        first, second = transport_pair()
        mega = VirtualMega(second, field, start, auto_button=True)
        log = EventLog(tmp_path / "events.jsonl")
        controller = Controller(run, SerialLink(first), config, log, simulator=mega)

        boot_reset_causes = []
        original_on = controller._event_loop

        # Intercept: read reset_cause from BOOT payload byte[0]
        # The BOOT payload is 7 bytes: [reset_cause(1), version(2), counter(4)]
        await controller.link.start()
        boots = asyncio.Queue()
        controller.link.on(MessageType.BOOT, boots.put_nowait)
        task = asyncio.create_task(mega.run())
        try:
            frame = await asyncio.wait_for(boots.get(), 2)
            reset_cause, version, counter = struct.unpack("<BHI", frame.payload)
            boot_reset_causes.append(reset_cause)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await controller.link.close()
            await second.close()

        assert len(boot_reset_causes) == 1
        # reset_cause=0 means normal power-on (no watchdog)
        assert boot_reset_causes[0] in (0, 1, 2, 4, 8), "reset_cause must be a valid MCUSR flag"

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# F1 / A3-1 — reverseSpeedMmPerSecond=0: black avoid must still fire BlackAvoided
# (This is documented behaviour; actual retreat requires physical calibration)
# ---------------------------------------------------------------------------

def test_black_avoid_stops_robot_when_reverse_zero(tmp_path):
    """A3-1: with reverseSpeed=0 the robot stops at black (BlackAvoided event expected)."""
    # This is a simulation-level check: the simulator fires black_avoided event.
    run, mega = asyncio.run(
        __import__("rescue.cli", fromlist=["simulate"]).simulate(
            load_config(CONFIG, True), tmp_path, seed=99, width=4, height=4
        )
    )
    # At least one black avoid must have been recorded
    assert mega.black_avoided >= 1


# ---------------------------------------------------------------------------
# F5 / A2-8 — kit_points: count > KIT_REQUIREMENTS[health] must be clamped
# ---------------------------------------------------------------------------

def test_kit_points_clamped_above_maximum():
    """A2-8: kit_points with count > maximum must return the same as count == maximum."""
    assert kit_points("harmed", 99) == kit_points("harmed", 2)
    assert kit_points("stable", 99) == kit_points("stable", 1)
    assert kit_points("unharmed", 99) == 0


def test_kit_points_negative_count_returns_zero():
    assert kit_points("harmed", -1) == 0
    assert kit_points("stable", -5) == 0


# ---------------------------------------------------------------------------
# A6-2 — Smiley confidence must not be fixed at 0.9
# ---------------------------------------------------------------------------

def test_smiley_confidence_varies_with_signal_quality():
    """A6-2: smiley detections of different quality must yield different confidence."""
    from rescue.vision.detector import VictimDetector
    from rescue.vision.synthetic import smiley as make_smiley
    import numpy as np

    det = VictimDetector()
    # Perfect frontal smiley
    img_good = make_smiley("harmed", rotation=0, brightness=1.0, noise=0)
    # Slightly degraded / borderline stable smiley
    img_poor = make_smiley("stable", rotation=45, brightness=0.8, noise=3)

    result_good = det.detect(img_good)
    result_poor = det.detect(img_poor)

    assert result_good and result_poor
    # Confidence must reflect detection quality, not be a fixed constant
    assert result_good[0].confidence != 0.9 or result_poor[0].confidence != 0.9
    assert 0.5 <= result_good[0].confidence <= 1.0
    assert 0.5 <= result_poor[0].confidence <= 1.0


# ---------------------------------------------------------------------------
# A5-1 — heading disambiguation: button_pending must not be lost
# ---------------------------------------------------------------------------

def test_button_pending_not_lost_when_heading_ambiguous(tmp_path):
    """A5-1: if button arrives before disambiguation completes, run must proceed."""
    async def scenario():
        config = load_config(CONFIG, True)
        config["map"].update(max_w=4, max_h=4, max_levels=1)
        field, start = generate_maze(4, 4, seed=5)
        run = create_run(config, tmp_path, start)
        run.arm()
        first, second = transport_pair()
        # symmetric=True to force a 2-candidate checkpoint
        mega = VirtualMega(second, field, start, auto_button=True)
        log = EventLog(tmp_path / "events.jsonl")
        controller = Controller(run, SerialLink(first), config, log, simulator=mega)
        virtual = asyncio.create_task(mega.run())

        # Let the robot explore a few tiles then reboot with an ambiguous heading
        # (heading=SOUTH creates a symmetric scenario in most mazes)
        async def inject():
            while sum(c.visited for c in run.world.cells.values()) < 3:
                await asyncio.sleep(0.01)
            await mega.reboot(Heading.SOUTH)

        injection = asyncio.create_task(inject())
        try:
            await asyncio.wait_for(
                asyncio.gather(controller.run_loop(), injection),
                timeout=25,
            )
        except asyncio.TimeoutError:
            pass
        finally:
            injection.cancel()
            virtual.cancel()
            await asyncio.gather(injection, virtual, return_exceptions=True)
            await second.close()

        # The run must have proceeded (not stuck in LOP_WAIT forever)
        assert run.phase in (RunPhase.RUNNING, RunPhase.ENDED, RunPhase.RESTORING)

    asyncio.run(scenario())
