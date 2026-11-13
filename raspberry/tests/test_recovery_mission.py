import asyncio
from pathlib import Path
import struct

import pytest

from rescue.application import Controller
from rescue.cli import create_run, simulate
from rescue.config import load_config
from rescue.logging import EventLog
from rescue.mission import Mission
from rescue.protocol_gen import MessageType
from rescue.run_state import RunPhase
from rescue.serial_link import SerialLink
from rescue.simulator import VirtualMega, generate_maze, transport_pair
from rescue.world_map import Floor, Heading, Victim

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


@pytest.mark.parametrize("heading", list(Heading))
def test_lop_controller_restores_all_orientations(tmp_path, heading):
    async def scenario():
        config = load_config(CONFIG, True)
        config["map"].update(max_w=4, max_h=4, max_levels=1)
        field, start = generate_maze(4, 4, 8)
        run = create_run(config, tmp_path, start)
        run.arm()
        first, second = transport_pair()
        mega = VirtualMega(second, field, start, auto_button=True)
        controller = Controller(run, SerialLink(first), config, EventLog(tmp_path / "events.jsonl"), simulator=mega)
        virtual = asyncio.create_task(mega.run())
        async def inject():
            while sum(c.visited for c in run.world.cells.values()) < 3:
                await asyncio.sleep(0.005)
            clock = run.game_started_at
            await mega.reboot(heading)
            assert run.game_started_at == clock
        injection = asyncio.create_task(inject())
        try:
            await asyncio.wait_for(asyncio.gather(controller.run_loop(), injection), 25)
            assert run.lop_count == 1
            assert run.phase == RunPhase.ENDED and run.ledger["exit"]
            assert sum(c.visited for c in run.world.cells.values()) == 15
            assert run.pose.position == run.start.position
            assert run.kits_remaining == mega.kits
            assert not mega.visited_black
        finally:
            injection.cancel()
            virtual.cancel()
            await asyncio.gather(injection, virtual, return_exceptions=True)
            await second.close()
    asyncio.run(scenario())


def test_multilevel_exploration_and_return(tmp_path):
    run, mega = asyncio.run(simulate(load_config(CONFIG, True), tmp_path, 3, 4, 4, 2))
    assert run.ledger["exit"]
    assert sum(c.visited for c in run.world.cells.values()) == sum(c.floor != Floor.BLACK for c in mega.field.cells.values())
    assert any(p.z == 1 and c.visited for p, c in run.world.cells.items())
    assert len(run.world.transitions) == 2
    assert len(run.ledger["ramps"]) == 1


class RecordingLink:
    def __init__(self, fail_deploy=False):
        self.actions = []
        self.fail_deploy = fail_deploy
        self.current = None
    async def command(self, kind, payload=b""):
        self.actions.append((kind, payload))
        self.current = kind
        return len(self.actions)
    async def wait_done(self, sequence, timeout):
        if self.current == MessageType.DEPLOY_KIT and self.fail_deploy:
            raise asyncio.TimeoutError()


@pytest.mark.parametrize("health, kits", [("harmed", 2), ("stable", 1), ("unharmed", 0)])
def test_identify_before_kits_and_never_duplicate(tmp_path, health, kits):
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()
        link = RecordingLink()
        mission = Mission(run, link, allowed_sides=[0])
        victim = Victim("smiley", health, 0)
        assert await mission.rescue("v", victim, 110, False)
        assert [kind for kind, _ in link.actions] == [MessageType.STOP, MessageType.LED] + [MessageType.DEPLOY_KIT] * kits
        assert victim.identified and victim.kits_delivered == kits
        count = len(link.actions)
        await mission.rescue("v", victim, 110, False)
        assert len(link.actions) == count + 1
        assert run.kits_remaining == 8 - kits
    asyncio.run(scenario())


def test_uncertain_delivery_is_reserved_not_replayed(tmp_path):
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()
        link = RecordingLink(True)
        mission = Mission(run, link, allowed_sides=[0])
        victim = Victim("smiley", "harmed", 0)
        with pytest.raises(asyncio.TimeoutError):
            await mission.rescue("v", victim, 100, None)
        assert run.kits_remaining == 7 and victim.deployment_uncertain
        assert victim.kits_delivered == 0
        await mission.rescue("v", victim, 100, None)
        assert sum(k == MessageType.DEPLOY_KIT for k, _ in link.actions) == 1
    asyncio.run(scenario())


def test_rejected_victims_never_light_or_deploy(tmp_path):
    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.arm()
        run.button()
        link = RecordingLink()
        mission = Mission(run, link)
        assert not await mission.rescue("v", Victim("smiley", "harmed", 0, .5), 100, None)
        assert not await mission.rescue("v", Victim("smiley", "harmed", 0), 151, None)
        run.world.cell(run.pose.position).floor = Floor.BLUE
        assert not await mission.rescue("v", Victim("smiley", "harmed", 0), 100, None)
        assert link.actions == []
    asyncio.run(scenario())


def test_game_deadline_interrupts_an_inflight_step(tmp_path):
    class DeadlineLink:
        connected = True
        def __init__(self):
            self.actions = []
            self.closed = False
        def on(self, kind, callback):
            pass
        async def start(self):
            pass
        async def execute(self, kind, payload=b"", timeout=30):
            self.actions.append(kind)
        async def close(self):
            self.closed = True

    class SlowController(Controller):
        async def _step(self):
            await asyncio.sleep(10)

    async def scenario():
        run = create_run(load_config(CONFIG, True), tmp_path)
        run.duration = 0.05
        run.arm()
        run.button()
        link = DeadlineLink()
        controller = SlowController(run, link, load_config(CONFIG, True), EventLog(tmp_path / "events.jsonl"))
        controller._restored = True
        await asyncio.wait_for(controller.run_loop(), 1)
        assert run.phase == RunPhase.ENDED
        assert MessageType.STOP in link.actions
        assert link.closed
    asyncio.run(scenario())
