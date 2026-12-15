import asyncio
import struct
from pathlib import Path

import pytest

from rescue.cli import create_run, simulate
from rescue.codec import FrameParser, ProtocolError, cobs_decode, encode_frame, Frame
from rescue.config import load_config
from rescue.protocol_gen import MessageType
from rescue.serial_link import LinkLostError, SerialLink
from rescue.simulator import VirtualMega, generate_maze, transport_pair
from rescue.world_map import Floor

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


@pytest.mark.parametrize("invalid", [b"\x02", b"\x05abc", b"\xff" + b"a" * 253])
def test_truncated_cobs_rejected(invalid):
    with pytest.raises(ProtocolError):
        cobs_decode(invalid)


def test_parser_discards_overflow_until_delimiter():
    valid = encode_frame(Frame(MessageType.STOP, 1))
    parser = FrameParser()
    assert parser.feed(b"\x01" * 200 + valid) == []
    assert parser.feed(valid) == [Frame(MessageType.STOP, 1)]


async def protocol_fixture(tmp_path, operation):
    config = load_config(CONFIG, True)
    config["map"].update(max_w=3, max_h=3, max_levels=1)
    field, start = generate_maze(3, 3)
    run = create_run(config, tmp_path, start)
    first, second = transport_pair()
    mega = VirtualMega(second, field, start)
    link = SerialLink(first)
    task = asyncio.create_task(mega.run())
    boots = asyncio.Queue()
    link.on(MessageType.BOOT, boots.put_nowait)
    await link.start()
    try:
        await asyncio.wait_for(boots.get(), 2)
        await operation(link, mega, run, boots)
    finally:
        await link.close()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await second.close()


def test_restore_ack_retry_and_completion_race(tmp_path):
    async def operation(link, mega, run, boots):
        link.transport.drop_next = 1
        await link.restore(run.restore_stream())
        assert mega.ready and not mega.started
        assert mega.restored_state["world"] == run.to_dict()["world"]
        sequence = await link.command(MessageType.STOP)
        await asyncio.sleep(0.1)
        await link.wait_done(sequence, 1)
        await mega.button()
        await link.execute(MessageType.LED, b"\x02", 2)
        assert mega.logical_light_seconds == 5
        mega.transport.drop_by_type[MessageType.CMD_DONE] = 1
        await link.execute(MessageType.LED, b"\x02", 2)
        assert mega.actions.count("LED") == 2
        assert mega.logical_light_seconds == 10
    asyncio.run(protocol_fixture(tmp_path, operation))


def test_reboot_mid_restore_keeps_motors_disabled(tmp_path):
    async def operation(link, mega, run, boots):
        mega.restart_at_chunk = 2
        with pytest.raises(LinkLostError):
            await link.restore(run.restore_stream())
        assert not mega.ready and not mega.started
        await asyncio.wait_for(boots.get(), 2)
        await link.restore(run.restore_stream())
        assert mega.ready and not mega.started
    asyncio.run(protocol_fixture(tmp_path, operation))


@pytest.mark.parametrize("seed", [1, 3, 8])
def test_random_maze_complete_return_without_black(tmp_path, seed):
    config = load_config(CONFIG, True)
    # Generous wall-clock budget: the game clock is scaled, but a loaded CI machine is slow.
    run, mega = asyncio.run(simulate(config, tmp_path, seed, 4, 4, timeout_s=180.0))
    reachable = sum(c.floor != Floor.BLACK for c in mega.field.cells.values())
    assert sum(c.visited for c in run.world.cells.values()) == reachable
    assert run.pose.position == run.start.position
    assert run.ledger["exit"]
    assert not mega.visited_black and mega.black_avoided == 1
    assert mega.blue_waits and min(mega.blue_waits) >= 5
    for position, cell in run.world.cells.items():
        if cell.visited:
            assert cell.walls == mega.field.cell(position).walls
