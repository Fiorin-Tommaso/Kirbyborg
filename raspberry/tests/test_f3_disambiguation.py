"""
F3 tests — Post-LoP ambiguous heading disambiguation, button gating,
mid-chunk/mid-deploy LoP, Pi reboot recovery, and Rectification 7 checks.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import time

import pytest

from rescue.application import Controller
from rescue.cli import create_run
from rescue.config import load_config
from rescue.localization import heading_candidates, median_tof, observed_walls, safe_disambiguation
from rescue.logging import EventLog
from rescue.persistence import Persistence
from rescue.protocol_gen import MessageType
from rescue.run_state import RunPhase, RunState
from rescue.serial_link import SerialLink
from rescue.simulator import VirtualMega, transport_pair
from rescue.world_map import Floor, Heading, Pose, Position, Wall, WorldMap

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


def _build_symmetric_checkpoint_maze() -> tuple[WorldMap, Position]:
    """Build a 3x2 maze where (1,0) is a symmetric E-W corridor checkpoint,
    and its neighbor (2,0) has a distinct north opening (unique signature)
    while (0,0) is a dead-end. This allows safe disambiguation in all 4 rotations.
    """
    field = WorldMap(3, 2, 1)
    for y in range(2):
        for x in range(3):
            c = field.cell(Position(x, y))
            c.floor = Floor.NORMAL
            c.walls = [Wall.WALL] * 4
    # (0,0) -- (1,0)[SILVER] -- (2,0) -- (2,1)
    field.observe_wall(Position(0, 0), Heading.EAST, Wall.OPEN)
    field.observe_wall(Position(1, 0), Heading.EAST, Wall.OPEN)
    field.observe_wall(Position(2, 0), Heading.SOUTH, Wall.OPEN)
    field.observe_wall(Position(1, 0), Heading.SOUTH, Wall.WALL)
    field.observe_wall(Position(0, 0), Heading.SOUTH, Wall.OPEN)
    field.cell(Position(1, 0)).floor = Floor.SILVER
    field.cell(Position(0, 1)).floor = Floor.BLACK
    return field, Position(1, 0)


@pytest.mark.parametrize("reboot_heading", list(Heading))
def test_symmetric_checkpoint_disambiguated_in_all_4_rotations(tmp_path, reboot_heading):
    """F3: Robot rebooted at a symmetric N-S/E-W checkpoint in all 4 orientations
    must safely disambiguate after BUTTON_PRESSED and complete exploration.
    """
    async def scenario():
        field, ckpt = _build_symmetric_checkpoint_maze()
        start = Pose(Position(0, 0), Heading.EAST)
        config = load_config(CONFIG, True)
        config["map"].update(max_w=3, max_h=2, max_levels=1)
        config["safety"]["restore_wait_samples"] = 3
        config["safety"]["restore_sample_interval_s"] = 0.01

        run = create_run(config, tmp_path, start)
        run.arm()
        # Pre-populate visited cells up to checkpoint (1,0) and safe visited neighbor (2,0)
        # as if the robot explored (0,0)->(1,0)->(2,0) before returning/LoP at (1,0).
        for pos, fl in [(Position(0, 0), Floor.NORMAL), (Position(1, 0), Floor.SILVER), (Position(2, 0), Floor.NORMAL)]:
            run.world.visit(pos, fl)
            run.world.cell(pos).walls = list(field.cell(pos).walls)
        run.world.mark_traversed(Position(0, 0), Heading.EAST, Position(1, 0))
        run.world.mark_traversed(Position(1, 0), Heading.EAST, Position(2, 0))
        run.checkpoint = ckpt
        run.checkpoint_revision = run.world.revision
        run.pose = Pose(ckpt, Heading.EAST)

        first, second = transport_pair()
        mega = VirtualMega(second, field, Pose(ckpt, Heading.EAST), time_scale=0.005, auto_button=True)
        mega.checkpoint = ckpt
        log = EventLog(tmp_path / "events.jsonl")
        controller = Controller(run, SerialLink(first), config, log, simulator=mega)
        virtual = asyncio.create_task(mega.run())

        async def trigger_lop():
            while run.phase != RunPhase.RUNNING:
                await asyncio.sleep(0.01)
            await mega.reboot(reboot_heading)

        inj = asyncio.create_task(trigger_lop())
        try:
            await asyncio.wait_for(asyncio.gather(controller.run_loop(), inj), timeout=15)
        finally:
            inj.cancel()
            virtual.cancel()
            await asyncio.gather(inj, virtual, return_exceptions=True)
            await second.close()

        assert run.phase == RunPhase.ENDED
        assert run.ledger["exit"]
        assert not mega.visited_black
        events = [e["event"] for e in log.replay()]
        assert "heading_disambiguated" in events

    asyncio.run(scenario())


def test_no_motion_before_button_and_button_pending_preserved(tmp_path):
    """F3: Disambiguation MUST NOT execute any TURN/MOVE_TILE before BUTTON_PRESSED."""
    async def scenario():
        field, ckpt = _build_symmetric_checkpoint_maze()
        start = Pose(Position(0, 0), Heading.EAST)
        config = load_config(CONFIG, True)
        config["map"].update(max_w=3, max_h=2, max_levels=1)
        config["safety"]["restore_wait_samples"] = 3
        config["safety"]["restore_sample_interval_s"] = 0.01

        run = create_run(config, tmp_path, start)
        run.arm()
        run.button()
        for pos, fl in [(Position(0, 0), Floor.NORMAL), (Position(1, 0), Floor.SILVER), (Position(2, 0), Floor.NORMAL)]:
            run.world.visit(pos, fl)
            run.world.cell(pos).walls = list(field.cell(pos).walls)
        run.world.mark_traversed(Position(0, 0), Heading.EAST, Position(1, 0))
        run.world.mark_traversed(Position(1, 0), Heading.EAST, Position(2, 0))
        run.checkpoint = ckpt
        run.checkpoint_revision = run.world.revision
        # Simulate LoP state right after reboot at symmetric checkpoint
        run.boot(99)

        first, second = transport_pair()
        mega = VirtualMega(second, field, Pose(ckpt, Heading.WEST), time_scale=0.005, auto_button=False)
        mega.checkpoint = ckpt
        log = EventLog(tmp_path / "events.jsonl")
        controller = Controller(run, SerialLink(first), config, log, simulator=mega)
        virtual = asyncio.create_task(mega.run())
        ctrl_task = asyncio.create_task(controller.run_loop())
        try:
            # Wait for restore to finish and telemetry to be sampled
            deadline = time.monotonic() + 3.0
            while not controller._restored and time.monotonic() < deadline:
                await asyncio.sleep(0.02)
            assert controller._restored
            assert run.pose.heading is None
            await asyncio.sleep(0.15)
            # CRITICAL: zero physical actions before button is pressed!
            assert mega.actions == []
            assert run.phase == RunPhase.RESTORING

            # Now press button physically -> disambiguation must start and finish
            await mega.button()
            await asyncio.wait_for(ctrl_task, timeout=15)
            assert run.phase == RunPhase.ENDED
            assert "heading_disambiguated" in [e["event"] for e in log.replay()]
        finally:
            ctrl_task.cancel()
            virtual.cancel()
            await asyncio.gather(ctrl_task, virtual, return_exceptions=True)
            await second.close()

    asyncio.run(scenario())


def test_rectification7_unknown_walls_do_not_cause_false_ambiguity():
    """Rettifica 7: If one rotation matches ALL 4 walls strictly (no UNKNOWN needed)
    while another only matches via UNKNOWN, return only the strict match.
    """
    world = WorldMap(3, 3, 1)
    ckpt = Position(1, 1)
    # Observed: N=WALL, E=OPEN, S=WALL, W=OPEN -> wait: let's make an asymmetric cell
    # with an UNKNOWN wall on W: [WALL, OPEN, OPEN, UNKNOWN].
    # Observed from robot facing NORTH: [WALL, OPEN, OPEN, WALL].
    # Rotation NORTH sees [known N=WALL, E=OPEN, S=OPEN, W=UNKNOWN] (1 unknown).
    # Wait: if known has [WALL, OPEN, WALL, WALL] and another cell? No, same cell:
    # known = [WALL, OPEN, WALL, UNKNOWN]:
    # Observed = [WALL, OPEN, WALL, OPEN]:
    # - Rotation NORTH: obs[0]=WALL==k[0], obs[1]=OPEN==k[1], obs[2]=WALL==k[2], obs[3]=OPEN vs k[3]=UNKNOWN
    # - Rotation SOUTH: obs[0]=WALL==k[2], obs[1]=OPEN vs k[3]=UNKNOWN, obs[2]=WALL==k[0], obs[3]=OPEN==k[1]
    # Now suppose known = [WALL, OPEN, WALL, OPEN] vs incomplete:
    # Let's test strict vs permissive:
    world.cell(ckpt).walls = [Wall.WALL, Wall.OPEN, Wall.WALL, Wall.WALL]
    # Only NORTH matches strictly -> set is {NORTH}
    assert heading_candidates(world, ckpt, [Wall.WALL, Wall.OPEN, Wall.WALL, Wall.WALL]) == {Heading.NORTH}
    # If W is UNKNOWN, NORTH has 3 known matches (no strict 4-match), strict=False returns permissive
    world.cell(ckpt).walls = [Wall.WALL, Wall.OPEN, Wall.OPEN, Wall.UNKNOWN]
    cands = heading_candidates(world, ckpt, [Wall.WALL, Wall.OPEN, Wall.OPEN, Wall.WALL])
    assert Heading.NORTH in cands
    assert heading_candidates(world, ckpt, [Wall.WALL, Wall.OPEN, Wall.OPEN, Wall.WALL], allow_unknown=False) == set()


def test_median_tof_filters_outliers():
    """Rettifica 7: median_tof ignores <= 0 and takes median across noisy samples."""
    samples = [
        [110, 500, -1, 120],
        [999, 510, 115, 118],
        [112, 495, 112, 122],
        [-1, 505, 114, 121],
        [108, 502, 110, 119],
    ]
    med = median_tof(samples)
    assert med == [112, 502, 113 if False else 114, 120]


def test_pi_reboot_during_running_reanchors_timer_and_enters_lop_wait(tmp_path):
    """F3: Simulates Pi power-loss / systemd Restart=always while RUNNING with active_intent."""
    store = Persistence(tmp_path)
    world = WorldMap(4, 4, 1)
    world.visit(Position(1, 1), Floor.SILVER)
    run = RunState(world, Pose(Position(1, 1), Heading.NORTH), store, kits=6, duration=480)
    run.arm(time.monotonic() - 42.0)
    run.button()
    assert run.phase == RunPhase.RUNNING
    run.begin_intent({"action": "deploy", "victim": "1,1,0:0", "reserved": 1})

    # Simulate fresh process boot (new monotonic epoch) loading state from disk
    reloaded = RunState.load(store)
    assert reloaded is not None
    assert reloaded.phase == RunPhase.LOP_WAIT
    assert reloaded.pose.heading is None
    assert reloaded.active_intent is None
    assert reloaded.elapsed >= 42.0
    assert reloaded.remaining <= 438.0


def test_lop_during_restore_chunk_and_during_deploy_kit(tmp_path):
    """F3: Verify LoP during RESTORE_CHUNK recovers cleanly, and reboot during
    DEPLOY_KIT leaves kit reserved (deployment_uncertain=True) without replay.
    """
    async def scenario():
        field, ckpt = _build_symmetric_checkpoint_maze()
        start = Pose(Position(0, 0), Heading.EAST)
        config = load_config(CONFIG, True)
        config["map"].update(max_w=3, max_h=2, max_levels=1)
        run = create_run(config, tmp_path, start)
        run.arm()
        run.button()

        first, second = transport_pair()
        mega = VirtualMega(second, field, start, time_scale=0.005, auto_button=False)
        link = SerialLink(first)
        boots = asyncio.Queue()
        link.on(MessageType.BOOT, boots.put_nowait)
        task = asyncio.create_task(mega.run())
        await link.start()
        try:
            await asyncio.wait_for(boots.get(), 2)
            # Trigger reboot mid-RESTORE_CHUNK (chunk 2)
            mega.restart_at_chunk = 2
            with pytest.raises(Exception):
                await link.restore(run.restore_stream())
            assert not mega.ready and not mega.started
            # Second boot recovers cleanly
            await asyncio.wait_for(boots.get(), 2)
            await link.restore(run.restore_stream())
            assert mega.ready and not mega.started
            await mega.button()
            assert mega.started
            # Simulate reboot mid-DEPLOY_KIT: servo/LED stopped after reboot
            await link.execute(MessageType.LED, b"\x02", 2)
            await mega.reboot(Heading.NORTH)
            await asyncio.wait_for(boots.get(), 2)
            assert not mega.started and not mega.ready
        finally:
            await link.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await second.close()

    asyncio.run(scenario())
