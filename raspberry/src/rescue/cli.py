"""Command-line entry point for simulation, calibration, run lifecycle, and log replay."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
import time

from .application import Controller
from .config import load_config, validate_for_hardware
from .logging import EventLog
from .persistence import Persistence
from .protocol_gen import MessageType
from .run_state import RunPhase, RunState
from .scoring import Scoring
from .serial_link import LinkLostError, PySerialTransport, SerialLink
from .simulator import VirtualMega, generate_maze, transport_pair
from .world_map import Floor, Heading, Pose, Position, WorldMap

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config.yaml"


def create_run(config, directory, start=None):
    dimensions = config["map"]
    world = WorldMap(dimensions["max_w"], dimensions["max_h"], dimensions["max_levels"])
    start = start or Pose(Position(world.width // 2, world.height // 2, 0), Heading.NORTH)
    world.visit(start.position, Floor.NORMAL)
    run = RunState(
        world, start, Persistence(directory),
        config["dispenser"]["capacity"], config["runtime"]["game_duration_s"],
    )
    run.save()
    return run


async def simulate(config, directory, seed=1, width=6, height=6, levels=1, scale=0.01, timeout_s=60.0):
    config["map"].update(max_w=width, max_h=height, max_levels=levels)
    field, start = generate_maze(width, height, seed, levels)
    run = create_run(config, directory, start)
    run.arm()
    pi_transport, mega_transport = transport_pair()
    mega = VirtualMega(mega_transport, field, start, scale, seed, auto_button=True)
    log = EventLog(Path(directory) / "events.jsonl")
    controller = Controller(run, SerialLink(pi_transport), config, log, simulator=mega)
    virtual_task = asyncio.create_task(mega.run())
    try:
        await asyncio.wait_for(controller.run_loop(), timeout_s)
    finally:
        mega.running = False
        virtual_task.cancel()
        await asyncio.gather(virtual_task, return_exceptions=True)
        await mega_transport.close()
    result = {
        "phase": run.phase.value,
        "visited": sum(c.visited for c in run.world.cells.values()),
        "black_avoided": mega.black_avoided,
        "entered_black": mega.visited_black,
        "blue_waits_logical_s": mega.blue_waits,
        "score": Scoring(run).estimate(),
        "state_directory": str(directory),
    }
    print(json.dumps(result, indent=2))
    return run, mega


async def run_hardware(config, directory):
    validate_for_hardware(config)
    store = Persistence(directory)
    run = RunState.load(store)
    if run is None or run.phase == RunPhase.IDLE:
        raise ValueError("Prepare and arm a run before starting the service")
    if run.phase == RunPhase.ENDED:
        return
    while run.phase != RunPhase.ENDED:
        if run.remaining <= 0:
            run.end()
            break
        try:
            link = SerialLink(PySerialTransport(config["serial"]["port"], config["serial"]["baudrate"]))
            cameras = []
            from .vision.camera import Camera
            try:
                for specification in config["vision"]["cameras"]:
                    cameras.append(Camera(**specification))
                controller = Controller(run, link, config, EventLog(Path(directory) / "events.jsonl"), cameras)
                await controller.run_loop()
            except BaseException:
                for camera in cameras:
                    camera.close()
                await link.close()
                raise
        except (OSError, LinkLostError):
            run.link_lost = True
            run.save()
            await asyncio.sleep(config["serial"]["reconnect_delay_s"])


async def calibrate(config, what):
    link = SerialLink(PySerialTransport(config["serial"]["port"], config["serial"]["baudrate"]))
    await link.start()
    try:
        await asyncio.sleep(0.25)
        await link.execute(MessageType.CALIBRATE, bytes([{"gyro": 0, "black": 1, "silver": 2, "save": 3}[what]]), 10)
    finally:
        await link.close()


def show_log(path: Path, follow: bool, only: str, skip_health: bool, color: bool, poll_s: float = 0.3,
             stop=None) -> int:
    """Print events.jsonl as readable Italian lines; with follow, keep printing new lines (like tail -f).

    `stop` is a callable used by tests to end the follow loop.
    """
    from .diagnostics import format_record, level

    levels = {"errori": {"ERRORE"}, "avvisi": {"ERRORE", "AVVISO"}, "tutto": {"ERRORE", "AVVISO", "INFO"}}[only]
    position = 0
    waiting_shown = False
    while True:
        if path.exists():
            if path.stat().st_size < position:
                position = 0  # file replaced (new run): start again from the top
            with path.open("r", encoding="utf-8") as stream:
                stream.seek(position)
                while True:
                    line = stream.readline()
                    if not line or not line.endswith("\n"):
                        break  # partial line still being written: read it next round
                    position = stream.tell()
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    if skip_health and record.get("event") == "health":
                        continue
                    if level(record) in levels:
                        print(format_record(record, color), flush=True)
        elif not waiting_shown:
            print(f"In attesa di {path} ...", flush=True)
            waiting_shown = True
        if not follow or (stop and stop()):
            return 0
        time.sleep(poll_s)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rescue Maze 2027 controller")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--state-dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    sim = commands.add_parser("simulate")
    sim.add_argument("--seed", type=int, default=1)
    sim.add_argument("--width", type=int, default=6)
    sim.add_argument("--height", type=int, default=6)
    sim.add_argument("--levels", type=int, default=1)
    sim.add_argument("--time-scale", type=float, default=0.01)
    commands.add_parser("run")
    commands.add_parser("status")
    commands.add_parser("new_run")
    arm = commands.add_parser("arm")
    arm.add_argument("--game-start-utc", type=float, default=None)
    commands.add_parser("end_run")
    calibration = commands.add_parser("calibrate")
    calibration.add_argument("what", choices=["gyro", "black", "silver", "save"])
    replay = commands.add_parser("replay")
    replay.add_argument("log", type=Path)
    log = commands.add_parser("log", help="Mostra il registro eventi in italiano (errori in rosso)")
    log.add_argument("--file", type=Path, help="events.jsonl da leggere (default: quello di --state-dir)")
    log.add_argument("-f", "--follow", action="store_true", help="Resta in ascolto e mostra i nuovi eventi")
    log.add_argument("--solo", choices=["errori", "avvisi", "tutto"], default="tutto", help="Filtra per livello")
    log.add_argument("--senza-stato", action="store_true", help="Nasconde le righe periodiche di stato")
    arguments = parser.parse_args(argv)
    config = load_config(arguments.config, arguments.command == "simulate")
    # Only `simulate` has --seed: every other command must not touch it.
    sim_suffix = f"simulation-{getattr(arguments, 'seed', 0)}-{time.time_ns()}"
    sub_dir = sim_suffix if arguments.command == "simulate" else "current"
    directory = arguments.state_dir or (Path(config["runtime"]["state_directory"]) / sub_dir)
    if arguments.command == "simulate":
        if min(arguments.width, arguments.height, arguments.levels) <= 0 or arguments.time_scale <= 0:
            parser.error("Positive dimensions and time scale required")
        if Persistence(directory).load() is not None:
            parser.error("Simulation requires an unused state directory")
        asyncio.run(
            simulate(
                config, directory, arguments.seed,
                arguments.width, arguments.height, arguments.levels, arguments.time_scale,
            )
        )
    elif arguments.command == "log":
        path = arguments.file or Path(directory) / "events.jsonl"
        try:
            show_log(path, arguments.follow, arguments.solo, arguments.senza_stato, sys.stdout.isatty())
        except KeyboardInterrupt:
            pass
    elif arguments.command == "replay":
        for record in EventLog(arguments.log).replay():
            print(json.dumps(record, ensure_ascii=False))
    elif arguments.command == "calibrate":
        run = RunState.load(Persistence(directory))
        if run and run.phase != RunPhase.IDLE and run.phase != RunPhase.ENDED:
            parser.error("Calibration is locked for an armed or active run")
        asyncio.run(calibrate(config, arguments.what))
    elif arguments.command == "run":
        asyncio.run(run_hardware(config, directory))
    elif arguments.command == "new_run":
        validate_for_hardware(config)
        existing = RunState.load(Persistence(directory))
        if existing is not None:
            parser.error("Choose an unused --state-dir; existing runs are never overwritten")
        create_run(config, directory)
        print("Prepared; arm at the scheduled game start before pressing the physical button")
    else:
        run = RunState.load(Persistence(directory))
        if run is None:
            parser.error("No saved run")
        if arguments.command == "arm":
            run.arm(arguments.game_start_utc)
        elif arguments.command == "end_run":
            if run.phase in (RunPhase.RUNNING, RunPhase.LOP_WAIT, RunPhase.RESTORING):
                parser.error("Stop the robot physically; end_run is only a pre/post-run laboratory command")
            run.end()
        summary = {
            "run_id": run.run_id, "phase": run.phase.value,
            "elapsed_s": run.elapsed, "remaining_s": run.remaining,
            "pose": run.pose.to_dict(), "kits": run.kits_remaining,
            "lop_count": run.lop_count, "score": Scoring(run).estimate(),
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
