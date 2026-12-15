"""Tests for readable diagnostics: failure names, telemetry health, Italian log viewer."""
import asyncio
import json
import re
import struct
from pathlib import Path

import pytest
import yaml

from rescue.cli import show_log
from rescue.diagnostics import (
    FAILURES, SENSOR_SLOTS, STATUS_BITS, MegaCommandError, format_record, health_summary, level,
    missing_sensors,
)
from rescue.logging import EventLog
from rescue.protocol_gen import MessageType
from rescue.serial_link import SerialLink
from rescue.simulator import VirtualMega, generate_maze, transport_pair
from rescue.world_map import Floor

ROOT = Path(__file__).resolve().parents[2]


def test_failure_names_match_protocol_yaml():
    spec = yaml.safe_load((ROOT / "shared" / "protocol.yaml").read_text(encoding="utf-8"))
    assert {code: name for code, (name, _) in FAILURES.items()} == {v: k for k, v in spec["enums"]["failure"].items()}


def test_sensor_slots_match_firmware_map_and_status_bits():
    config_h = (ROOT / "firmware" / "include" / "config.h").read_text(encoding="utf-8")
    block = config_h[config_h.index("TODO_SENSOR_CHANNEL_MAP[MAX_SENSOR_COUNT]"):]
    block = block[:block.index("};")]
    assert re.findall(r"// (CN\d)", block) == [cn for cn, _ in SENSOR_SLOTS]
    main_cpp = (ROOT / "firmware" / "src" / "main.cpp").read_text(encoding="utf-8")
    for bit in STATUS_BITS:
        assert f"flags |= {bit}" in main_cpp


def test_mega_command_error_is_readable():
    error = MegaCommandError(bytes([7, 5]), "MOVE_TILE")
    assert isinstance(error, RuntimeError)
    assert error.name == "sensor_lost" and error.reason == 5 and error.command == "MOVE_TILE"
    assert "MOVE_TILE" in str(error) and "sensore perso" in str(error)
    assert MegaCommandError(bytes([1, 99])).name == "code_99"


def test_link_execute_raises_named_failure(tmp_path):
    async def scenario():
        field, start = generate_maze(3, 3)
        first, second = transport_pair()
        mega = VirtualMega(second, field, start)
        link = SerialLink(first)
        task = asyncio.create_task(mega.run())
        await link.start()
        try:
            await asyncio.sleep(0.2)
            # Not restored yet: the virtual Mega refuses motion.
            with pytest.raises(MegaCommandError) as caught:
                await link.execute(MessageType.MOVE_TILE, struct.pack("<Bhhh", 1, 0, 0, 0), 2)
            return caught.value
        finally:
            await link.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await second.close()

    error = asyncio.run(scenario())
    assert error.command == "MOVE_TILE"
    assert error.name in {name for name, _ in FAILURES.values()}


def test_missing_sensors_and_health_summary():
    assert missing_sensors(0xFF) == []
    assert missing_sensors(0xFF & ~(1 << 6)) == ["CN5 colore sx"]
    telemetry = {
        "tof": [55, 65, -1, 300], "floor": Floor.NORMAL, "yaw": 90.04, "pitch": 0.0, "current": 0.4,
        "valid": 0xFF & ~(1 << 2), "status": 0x01 | 0x02 | 0x20, "free_ram": 3000, "started": True,
    }
    summary = health_summary(telemetry)
    assert summary["missing"] == ["CN1 ToF avanti-sx"]
    assert "guasto_driver" in summary["status"] and "calibrato" in summary["status"]
    assert level({"event": "health", **summary}) == "AVVISO"


def test_format_levels_and_italian_text():
    assert level({"event": "action_failed"}) == "ERRORE"
    assert level({"event": "firmware_log", "text": "SENSORE_PERSO CN5"}) == "ERRORE"
    assert level({"event": "firmware_log", "text": "GYRO_PRONTO bias_cdps=3"}) == "INFO"
    assert level({"event": "stall"}) == "AVVISO"
    assert level({"event": "turn_done"}) == "INFO"
    line = format_record({"timestamp": "2026-12-15T10:00:00+00:00", "event": "sensor_change",
                          "lost": ["CN5 colore sx"], "returned": []})
    assert "sensori cambiati" in line and "persi: CN5 colore sx" in line
    colored = format_record({"timestamp": "x", "event": "link_lost"}, color=True)
    assert colored.startswith("\033[31;1m") and "PERSO" in colored


def test_show_log_filters_and_follows(tmp_path, capsys):
    path = tmp_path / "events.jsonl"
    log = EventLog(path)
    log.write("turn_done", heading=1, degrees=90)
    log.write("health", tof=[1, 2, 3, 4], floor="NORMAL", yaw=0, current_a=0.1, missing=[], status=[])
    log.write("action_failed", error="Mega command MOVE_TILE failed: fault (guasto)")
    show_log(path, follow=False, only="errori", skip_health=False, color=False)
    out = capsys.readouterr().out
    assert "comando FALLITO" in out and "rotazione" not in out
    show_log(path, follow=False, only="tutto", skip_health=True, color=False)
    out = capsys.readouterr().out
    assert "rotazione completata" in out and "pavimento" not in out

    rounds = iter(range(3))

    def stop():
        index = next(rounds)
        if index == 0:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"timestamp": "t", "event": "link_lost"}) + "\n")
        return index >= 2

    show_log(path, follow=True, only="errori", skip_health=False, color=False, poll_s=0.01, stop=stop)
    out = capsys.readouterr().out
    assert out.count("comando FALLITO") == 1 and "collegamento col Mega PERSO" in out


def test_show_log_waits_for_missing_file(tmp_path, capsys):
    show_log(tmp_path / "nope.jsonl", follow=False, only="tutto", skip_health=False, color=False)
    assert "In attesa" in capsys.readouterr().out


def test_simulation_writes_health_records(tmp_path):
    from rescue.cli import simulate
    from rescue.config import load_config
    config = load_config(ROOT / "raspberry" / "config.yaml", True)
    asyncio.run(simulate(config, tmp_path, 2, 3, 3, timeout_s=120.0))
    events = [json.loads(line)["event"] for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert "health" in events
    assert "sensor_change" not in events  # the virtual Mega never loses a sensor


def test_cli_commands_other_than_simulate_do_not_crash(tmp_path, capsys):
    # Regression: main() read arguments.seed for every command, crashing `run`, `status`, `log`...
    from rescue.cli import main
    main(["--config", str(ROOT / "raspberry" / "config.yaml"), "--state-dir", str(tmp_path), "log"])
    assert "In attesa" in capsys.readouterr().out
    with pytest.raises(SystemExit) as caught:
        main(["--config", str(ROOT / "raspberry" / "config.yaml"), "--state-dir", str(tmp_path), "status"])
    assert caught.value.code == 2  # "No saved run", a clean argparse error
