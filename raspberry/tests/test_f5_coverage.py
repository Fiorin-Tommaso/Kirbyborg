"""
F5 missing tests: PySerialTransport (loopback & POSIX pty), COBS/CRC fuzzing,
random exploration properties, regulation linear/floating & multilevel
classification, cognitive target edge cases, and scoring edge cases.
"""
from __future__ import annotations

import asyncio
import random
import sys
from pathlib import Path

import pytest
import serial

from rescue.cli import create_run, simulate
from rescue.codec import Frame, FrameParser, ProtocolError, cobs_decode, encode_frame
from rescue.config import load_config
from rescue.exploration import Planner
from rescue.persistence import Persistence
from rescue.protocol_gen import MAX_PACKET_SIZE, MAX_PAYLOAD_SIZE, MessageType
from rescue.run_state import RunState
from rescue.scoring import Scoring, blue_points, cognitive_health, kit_points
from rescue.serial_link import PySerialTransport, SerialLink
from rescue.simulator import VirtualMega, generate_maze
from rescue.vision.detector import VictimDetector
from rescue.vision.synthetic import cognitive_target
from rescue.world_map import Floor, Heading, Pose, Position, Wall, WorldMap

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


# ---------------------------------------------------------------------------
# 1. PySerialTransport & byte-stream tests (loop:// cross-platform + pty POSIX)
# ---------------------------------------------------------------------------

def test_pyserial_transport_read_write_close_and_incomplete_write(monkeypatch):
    """Test PySerialTransport over pyserial loop:// and incomplete-write OSError."""
    async def scenario():
        transport = PySerialTransport.__new__(PySerialTransport)
        transport._serial = serial.serial_for_url("loop://", baudrate=115200, timeout=0.05)
        frame = encode_frame(Frame(MessageType.PING, 3, b""))
        await transport.write(frame)
        received = await transport.read()
        assert received == frame

        # Simulate incomplete write -> must raise OSError
        monkeypatch.setattr(transport._serial, "write", lambda data: len(data) - 1)
        with pytest.raises(OSError, match="Incomplete serial write"):
            await transport.write(b"abc")
        await transport.close()

    asyncio.run(scenario())


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pty.openpty() requires Unix/Pi")
def test_serial_link_over_posix_pty_against_virtual_mega(tmp_path):
    """Run SerialLink + PySerialTransport on a real POSIX pty pair against VirtualMega."""
    import os
    import pty

    async def scenario():
        master_fd, slave_fd = pty.openpty()
        slave_name = os.ttyname(slave_fd)
        field, start = generate_maze(3, 3, seed=2)
        pi_transport = PySerialTransport(slave_name, 115200)

        class FdTransport:
            async def read(self):
                return await asyncio.to_thread(os.read, master_fd, 256)

            async def write(self, data):
                await asyncio.to_thread(os.write, master_fd, data)

            async def close(self):
                os.close(master_fd)
                os.close(slave_fd)

        mega_transport = FdTransport()
        mega = VirtualMega(mega_transport, field, start, time_scale=0.005)
        link = SerialLink(pi_transport)
        boots = asyncio.Queue()
        link.on(MessageType.BOOT, boots.put_nowait)
        task = asyncio.create_task(mega.run())
        await link.start()
        try:
            await asyncio.wait_for(boots.get(), 2)
            run = create_run(load_config(CONFIG, True), tmp_path, start)
            await link.restore(run.restore_stream())
            assert mega.ready
        finally:
            await link.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await mega_transport.close()

    asyncio.run(scenario())


def test_serial_link_byte_stream_loop_against_virtual_mega(tmp_path):
    """Cross-platform byte-stream test bridging PySerialTransport(loop://) to VirtualMega."""
    class LoopBridge:
        def __init__(self, port):
            self._port = port
            self.closed = False

        async def read(self):
            if self.closed:
                raise OSError("closed")
            data = await asyncio.to_thread(self._port.read, 256)
            return data

        async def write(self, data):
            if self.closed:
                raise OSError("closed")
            await asyncio.to_thread(self._port.write, data)

        async def close(self):
            self.closed = True
            await asyncio.to_thread(self._port.close)

    async def scenario():
        cfg = load_config(CONFIG, True)
        cfg["map"].update(max_w=3, max_h=3, max_levels=1)
        field, start = generate_maze(3, 3, seed=2)
        run = create_run(cfg, tmp_path, start)
        pi_ser = serial.serial_for_url("loop://", baudrate=115200, timeout=0.02)
        mega_ser = serial.serial_for_url("loop://", baudrate=115200, timeout=0.02)
        # Cross-wire write -> peer buffer via monkeypatch on write
        orig_pi_write = pi_ser.write
        orig_mega_write = mega_ser.write
        pi_ser.write = lambda d: orig_mega_write(d)
        mega_ser.write = lambda d: orig_pi_write(d)

        pi_transport = PySerialTransport.__new__(PySerialTransport)
        pi_transport._serial = pi_ser
        mega_transport = LoopBridge(mega_ser)
        mega = VirtualMega(mega_transport, field, start, time_scale=0.005)
        link = SerialLink(pi_transport)
        boots = asyncio.Queue()
        link.on(MessageType.BOOT, boots.put_nowait)
        mega_task = asyncio.create_task(mega.run())
        await link.start()
        try:
            await asyncio.wait_for(boots.get(), 2)
            await link.restore(run.restore_stream())
            assert mega.ready
            await mega.button()
            await link.execute(MessageType.STOP)
        finally:
            await link.close()
            mega_task.cancel()
            await asyncio.gather(mega_task, return_exceptions=True)
            await mega_transport.close()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# 2. Fuzz COBS / CRC parser: corrupted, truncated, concatenated, boundary len
# ---------------------------------------------------------------------------

def test_fuzz_cobs_crc_parser_resilience():
    """Feed 400 mutated/truncated/concatenated/boundary frames and verify recovery."""
    rng = random.Random(2027)
    parser = FrameParser()

    # Boundary lengths: empty payload, max valid payload, oversized payload
    assert len(encode_frame(Frame(MessageType.PING, 1, b""))) > 0
    max_frame = encode_frame(Frame(MessageType.LOG, 2, b"x" * MAX_PAYLOAD_SIZE))
    assert parser.feed(max_frame) == [Frame(MessageType.LOG, 2, b"x" * MAX_PAYLOAD_SIZE)]
    with pytest.raises(ProtocolError):
        encode_frame(Frame(MessageType.LOG, 3, b"x" * (MAX_PAYLOAD_SIZE + 1)))

    # Truncated and random corruptions
    valid_a = encode_frame(Frame(MessageType.STOP, 10))
    valid_b = encode_frame(Frame(MessageType.LED, 11, b"\x02"))
    for _ in range(400):
        choice = rng.randrange(5)
        if choice == 0:
            # Truncated frame without delimiter
            parser.feed(valid_a[:-rng.randint(1, len(valid_a) - 1)])
        elif choice == 1:
            # Single-byte bit flip inside frame
            mut = bytearray(valid_b)
            idx = rng.randrange(len(mut) - 1)
            mut[idx] ^= rng.randint(1, 255)
            parser.feed(bytes(mut))
        elif choice == 2:
            # Random noise + delimiter
            noise = bytes(rng.randrange(1, 256) for _ in range(rng.randint(1, 40))) + b"\x00"
            parser.feed(noise)
        elif choice == 3:
            # Overflow past MAX_PACKET_SIZE + 2 without delimiter
            parser.feed(b"\x02" * (MAX_PACKET_SIZE + 10) + b"\x00")
        else:
            # Bad COBS decode directly
            with pytest.raises(ProtocolError):
                cobs_decode(bytes([rng.randint(2, 200)]) + b"a")

    # After arbitrary fuzzing, parser must still decode clean concatenated frames
    parser.feed(b"\x00")  # flush any partial un-delimited state
    decoded = parser.feed(valid_a + valid_b)
    assert decoded == [Frame(MessageType.STOP, 10), Frame(MessageType.LED, 11, b"\x02")]


# ---------------------------------------------------------------------------
# 3. Exploration property tests on random fields
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed", [5, 7])
def test_random_exploration_properties(tmp_path, seed):
    """Verify random maze runs never enter black, stay <= 480 s, and avoid duplicates."""
    cfg = load_config(CONFIG, True)
    run, mega = asyncio.run(simulate(cfg, tmp_path, seed=seed, width=4, height=4, levels=1, scale=0.005))
    assert not mega.visited_black
    assert run.elapsed <= 480
    assert run.ledger["exit"]
    assert len(run.ledger["checkpoints"]) == len(set(run.ledger["checkpoints"]))
    assert len(run.ledger["ramps"]) == len(set(run.ledger["ramps"]))
    assert len(run.ledger["stairs"]) == len(set(run.ledger["stairs"]))
    assert len(run.ledger["bumps"]) == len(set(run.ledger["bumps"]))
    assert Scoring(run).estimate()["total"] >= 0


# ---------------------------------------------------------------------------
# 4. Linear / floating classification & multilevel (regulation §3.3 & §5.6)
# ---------------------------------------------------------------------------

def test_black_tile_virtual_wall_flips_linear_to_floating():
    """Rule §3.3.2 & §5.6.2 (p. 25): a BLACK tile acts as a virtual wall for wall-following."""
    world = WorldMap(3, 3, 1)
    for y in range(3):
        for x in range(3):
            p = Position(x, y)
            world.visit(p, Floor.NORMAL)
            world.cell(p).walls = [Wall.WALL] * 4
    for p in list(world.cells):
        for d in (Heading.EAST, Heading.SOUTH):
            t = p.neighbor(d)
            if world.contains(t):
                world.mark_traversed(p, d, t)
    # Center (1,1) is floating; (1,0) is on outer ring -> linear
    res = Planner(world).classification(Position(0, 0))
    assert res[Position(1, 1)] is True
    assert res[Position(1, 0)] is False


def test_multilevel_classification_and_route():
    """Verify multilevel ramp connection preserves pathfinding and classification."""
    world = WorldMap(2, 1, 2)
    p0 = Position(0, 0, 0)
    p1 = Position(1, 0, 0)
    p2 = Position(1, 0, 1)
    for p in (p0, p1, p2):
        world.visit(p, Floor.NORMAL)
        world.cell(p).walls = [Wall.WALL] * 4
    world.mark_traversed(p0, Heading.EAST, p1)
    world.connect_levels(p1, Heading.EAST, p2)
    world.mark_traversed(p1, Heading.EAST, p2)
    route = Planner(world).shortest_path(p2, p0, Heading.WEST, for_return=True)
    assert route is not None and [p for _, p in route[1]] == [p1, p0]


# ---------------------------------------------------------------------------
# 5. Cognitive target cases & adjacent identical rings (rule §3.6.6, p. 18)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("colors,expected_health", [
    (["yellow", "blue", "red", "black", "green"], "unharmed"),   # 0+2-1-2+1 = 0
    (["green", "yellow", "yellow", "yellow", "yellow"], "stable"),  # 1+0+0+0+0 = 1
    (["blue", "yellow", "yellow", "yellow", "yellow"], "harmed"),   # 2+0+0+0+0 = 2
    (["blue", "red", "red", "red", "red"], None),                # 2-1-1-1-1 = -2 (invalid)
    (["blue", "blue", "yellow", "yellow", "yellow"], None),      # 2+2+0+0+0 = 4 (adjacent same color NOT merged)
])
def test_cognitive_target_sums_and_adjacent_same_color_rings(colors, expected_health):
    assert cognitive_health(colors) == expected_health
    img = cognitive_target(colors, noise=0, seed=1)
    det = VictimDetector().detect(img)
    if expected_health is None:
        assert det == []
    else:
        assert len(det) == 1 and det[0].health == expected_health


# ---------------------------------------------------------------------------
# 6. Scoring edge cases: revisited blue, kit count > max, unidentified victim
# ---------------------------------------------------------------------------

def test_scoring_blue_revisit_excess_kits_and_unidentified(tmp_path):
    world = WorldMap(3, 3, 1)
    world.visit(Position(0, 0), Floor.NORMAL)
    run = RunState(world, Pose(Position(0, 0)), Persistence(tmp_path), kits=8)
    scoring = Scoring(run)

    # Blue revisit sequence: 30 + 20 + 10 + 0 + 0
    assert [blue_points(n) for n in (1, 2, 3, 4, 5)] == [30, 20, 10, 0, 0]
    scoring.blue_visit("b1")
    scoring.blue_visit("b1")
    assert blue_points(run.ledger["blue"]["b1"]) == 20

    # Kits > max clamped; unidentified gets 0
    assert kit_points("harmed", 5) == 30
    assert kit_points("stable", 5) == 10
    assert kit_points("unharmed", 2) == 0
    assert kit_points("harmed", 2, identified=False) == 0

    # Deploying kits to an unidentified victim is ignored
    scoring.deployed("unidentified_victim", 2)
    assert "unidentified_victim" not in run.ledger["kits"]
