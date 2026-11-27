from __future__ import annotations

import asyncio
import struct
import time

from .exploration import Planner
from .localization import heading_candidates, observed_walls
from .logging import EventLog
from .mission import Mission
from .protocol_gen import MessageType, PROTOCOL_VERSION
from .run_state import RunPhase, RunState
from .serial_link import LinkLostError, SerialLink
from .world_map import Floor, Heading, Pose, Position, Victim, Wall


class Controller:
    def __init__(self, run: RunState, link: SerialLink, config: dict, log: EventLog, cameras=(), simulator=None):
        self.run, self.link, self.config, self.log = run, link, config, log
        runtime = config["runtime"]
        self.planner = Planner(run.world, runtime["seconds_per_tile"], runtime["seconds_per_turn"],
                               config["exploration"]["blue_revisit_cost"], config["exploration"]["dangerous_zone_cost"],
                               runtime["return_path_margin"], runtime["return_safety_s"])
        self.mission = Mission(run, link, config["vision"]["confidence_threshold"], config["dispenser"]["sides"], config["safety"]["victim_max_distance_mm"], config=config)
        self.cameras = cameras
        self.simulator = simulator
        self.telemetry = None
        self.events = asyncio.Queue()
        self.restore_lock = asyncio.Lock()
        self.target = None
        self.transition_delta = 0
        self._move_features = set()
        self.returning = False
        self.finished = False
        self._restored = False
        self._boot_epoch = 0
        self._tasks = []
        self._last_save = time.monotonic()
        self._observation_after = 0.0
        self._telemetry_generation = 0
        self._observation_generation = 0
        self._button_pending = False
        self._disconnect_since = None
        self._return_fail_count = 0
        link.on(None, self.events.put_nowait)

    async def run_loop(self):
        await self.link.start()
        self._tasks = [asyncio.create_task(self._event_loop())]
        try:
            while not self.finished:
                if self.run.phase == RunPhase.ENDED:
                    break
                if self.run.remaining <= 0:
                    try:
                        await self.link.execute(MessageType.STOP)
                    except (OSError, RuntimeError, ConnectionError, asyncio.TimeoutError):
                        pass
                    self.run.end()
                    break
                self.run.link_lost = not self.link.connected
                if self.run.link_lost:
                    if self._disconnect_since is None:
                        self._disconnect_since = time.monotonic()
                    if time.monotonic() - self._disconnect_since >= self.config["serial"]["reconnect_delay_s"]:
                        self.run.interrupt()
                        raise LinkLostError("Reconnect required; physical recovery remains mandatory")
                else:
                    self._disconnect_since = None
                if self.run.link_lost or self.run.phase != RunPhase.RUNNING or not self._restored or self.run.pose.heading is None:
                    await asyncio.sleep(0.02)
                    continue
                if time.monotonic() - self._last_save >= self.config["runtime"]["periodic_save_s"]:
                    self.run.save()
                    self._last_save = time.monotonic()
                try:
                    await asyncio.wait_for(self._step(), self.run.remaining)
                except (LinkLostError, OSError, RuntimeError, asyncio.TimeoutError) as error:
                    self.log.write("action_failed", error=str(error), durable=True)
                    self.target = None
                    self.run.active_intent = None
                    self.run.save()
                    if self.run.phase == RunPhase.RUNNING:
                        self.run.link_lost = True
                        self.run.phase = RunPhase.LOP_WAIT
                        self._restored = False
                        self.run.save()
                    await asyncio.sleep(0.02)
        finally:
            self.finished = True
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            await self.link.close()
            for camera in self.cameras:
                camera.close()
            self.log.write("controller_stopped", phase=self.run.phase.value, durable=True)

    async def _event_loop(self):
        while not self.finished:
            frame = await self.events.get()
            try:
                if frame.message_type == MessageType.BOOT:
                    if len(frame.payload) != 7:
                        raise ValueError("Invalid BOOT payload")
                    # A3-7: parse resetCause so the Pi can distinguish anomalies.
                    # Byte 0 = MCUSR flags: bit0=PORF, bit1=EXTRF, bit2=BORF, bit3=WDRF
                    reset_cause, version, counter = struct.unpack("<BHI", frame.payload)
                    if version != PROTOCOL_VERSION:
                        raise ValueError("Firmware protocol mismatch")
                    self._boot_epoch += 1
                    self.telemetry = None
                    self._button_pending = False
                    self._restored = False
                    self.target = None
                    restarted = self.run.boot(counter)
                    # Watchdog reset (WDRF=bit3) and brown-out (BORF=bit2) are anomalous.
                    is_watchdog = bool(reset_cause & 0x08)
                    is_brownout = bool(reset_cause & 0x04)
                    event_name = (
                        "wdrf_lop" if is_watchdog else "borf_lop" if is_brownout else "lop"
                    ) if restarted else (
                        "wdrf_boot" if is_watchdog else "borf_boot" if is_brownout else "boot"
                    )
                    self.log.write(event_name, boot_counter=counter, reset_cause=reset_cause, durable=True)
                    self._tasks.append(asyncio.create_task(self._restore(self._boot_epoch)))
                elif frame.message_type == MessageType.TELEMETRY and len(frame.payload) == 32:
                    self._telemetry_generation += 1
                    values = struct.unpack("<4hhhhBHBHBBBB4H", frame.payload)
                    self.telemetry = {"tof": list(values[:4]), "yaw": values[4] / 100, "pitch": values[5] / 100, "roll": values[6] / 100,
                                      "floor": Floor(values[7]), "current": values[8] / 1000, "valid": values[9], "free_ram": values[10],
                                      "started": bool(values[12]), "stopped": bool(values[13]), "hardware": bool(values[14]),
                                      "floor_rgbc": list(values[15:19]), "received": time.monotonic()}
                elif frame.message_type == MessageType.BUTTON_PRESSED:
                    self._button_pending = True
                    if self._restored:
                        self.run.button()
                        self._button_pending = False
                        self.log.write("button", phase=self.run.phase.value, durable=True)
                elif frame.message_type == MessageType.EVENT:
                    await self._event(frame.payload)
                elif frame.message_type == MessageType.LOG:
                    self.log.write("firmware_log", text=frame.payload.decode("utf-8", "replace"))
            except (ValueError, RuntimeError) as error:
                self.log.write("invalid_event", error=str(error), durable=True)
            finally:
                self.events.task_done()

    async def _restore(self, epoch: int):
        async with self.restore_lock:
            try:
                if epoch != self._boot_epoch or self.run.phase == RunPhase.ENDED:
                    return
                await self.link.restore(self.run.restore_stream())
                if epoch != self._boot_epoch:
                    return
                self.run.restore_ready()
                if self.run.pose.heading is None:
                    for _ in range(50):
                        if self.telemetry and time.monotonic() - self.telemetry["received"] < 0.3:
                            candidates = heading_candidates(self.run.world, self.run.checkpoint, observed_walls(self.telemetry["tof"], 200))
                            if len(candidates) == 1:
                                self.run.pose.heading = next(iter(candidates))
                                break
                        await asyncio.sleep(0.02)
                    if self.run.pose.heading is None:
                        self.log.write("heading_ambiguous", durable=True)
                        return
                await self.link.execute(MessageType.CONFIG_SET, bytes([0, int(self.run.pose.heading)]))
                self.run.save()
                self._restored = True
                if self._button_pending:
                    self.run.button()
                    self._button_pending = False
                self.log.write("restore_completed", position=self.run.pose.position.key(), durable=True)
            except (LinkLostError, OSError, RuntimeError, asyncio.TimeoutError, ValueError) as error:
                self.log.write("restore_failed", error=str(error), durable=True)

    def _observe(self):
        if not self.telemetry or time.monotonic() - self.telemetry["received"] > 0.3:
            return
        if self.telemetry["valid"] & 3 != 3:
            return
        position, heading = self.run.pose.position, self.run.pose.heading
        self.log.write("observation", position=position.key(), heading=int(heading), tof=self.telemetry["tof"])
        for relative, wall in enumerate(observed_walls(self.telemetry["tof"], 200)):
            if wall != Wall.UNKNOWN:
                self.run.world.observe_wall(position, heading.turn(relative), Wall(wall))
        self.run.world.cell(position).unverified = False
        self.run.save()

    async def _event(self, payload: bytes):
        if len(payload) != 2:
            raise ValueError("Invalid event size")
        kind, data = payload
        if kind == 1 and self.target is not None:
            target = self.target
            if self.transition_delta:
                target = Position(target.x, target.y, self.run.pose.position.z + self.transition_delta)
                self.run.world.connect_levels(self.run.pose.position, self.run.pose.heading, target)
                self.run.world.cell(target).ramp = True
            source = self.run.pose.position
            self.run.world.mark_traversed(source, self.run.pose.heading, target)
            self.run.visit(target, Floor(data))
            for feature in self._move_features:
                setattr(self.run.world.cell(target), feature, True)
                category = {"ramp": "ramps", "stairs": "stairs", "speedbump": "bumps"}[feature]
                identity = "|".join(sorted([source.key(), target.key()])) if feature == "ramp" else target.key()
                self.mission.scoring.unique(category, identity)
            if data == Floor.SILVER:
                self.mission.scoring.unique("checkpoints", target.key())
                self.log.write("snapshot", checkpoint=target.key(), durable=True)
            if data == Floor.BLUE:
                self.mission.scoring.blue_visit(target.key())
            if data == Floor.RED:
                self.run.world.cell(target).in_dangerous_zone = True
            self.log.write("tile_entered", position=target.key(), floor=Floor(data).name, durable=True)
        elif kind in (2, 3):
            self.transition_delta = (1 if kind == 2 else -1) if data == 1 else 0
            self._move_features.add("ramp")
        elif kind in (4, 5):
            self._move_features.add("stairs" if kind == 4 else "speedbump")
        elif kind == 6 and self.target is not None:
            self.run.world.cell(self.target).floor = Floor.BLACK
            self.run.save()
            self.log.write("black_avoided", position=self.target.key(), durable=True)
        elif kind == 7:
            self.log.write("blue_wait_done", durable=True)
        elif kind == 8:
            self.log.write("stall", durable=True)

    async def _scan_victims(self):
        if not self.telemetry or not self.telemetry["stopped"]:
            return
        position = self.run.pose.position
        classification = self.planner.classification(self.run.start.position)
        self.mission.scoring.reclassify(classification)
        cell = self.run.world.cell(position)
        if self.simulator:
            source = self.simulator.field.cell(position)
            for side, victim in source.victims.items():
                cell.victims.setdefault(side, Victim(**vars(victim)))
            detections = []
            for side, victim in cell.victims.items():
                relative = (int(side) - int(self.run.pose.heading)) % 4
                victim.side = self.config["dispenser"]["camera_sides"][relative]
                detections.append((side, victim, 110))
        else:
            from .vision.detector import VictimDetector
            detector = VictimDetector(self.config["vision"]["confidence_threshold"], self.config["vision"]["color_calibration"])
            detections = []
            for camera in self.cameras:
                # A6-1: ensure the ToF on the camera's side is fresh and valid before blinking.
                if time.monotonic() - self.telemetry["received"] > 0.3:
                    continue
                distance = self.telemetry["tof"][camera.side]
                if distance <= 0:
                    self.log.write("victim_distance_unreliable", side=camera.side, distance=distance)
                    continue
                for detection in await camera.detections(detector, distance):
                    side = str(int(self.run.pose.heading.turn(camera.side)))
                    dispenser_side = self.config["dispenser"]["camera_sides"][camera.side]
                    victim = cell.victims.setdefault(side, Victim(detection.kind, detection.health, dispenser_side, detection.confidence))
                    victim.side = dispenser_side
                    victim.confidence = detection.confidence
                    detections.append((side, victim, distance))
        for side, victim, distance in detections:
            await self.mission.rescue(f"{position.key()}:{side}", victim, distance, classification.get(position))

    async def _step(self):
        if self._telemetry_generation < self._observation_generation or not self.telemetry or not self.telemetry["stopped"] or self.telemetry["received"] <= self._observation_after or time.monotonic() - self.telemetry["received"] > 0.3:
            await asyncio.sleep(0.03)
            return
        self._observe()
        await self._scan_victims()
        position = self.run.pose.position
        reserve = self.planner.return_reserve(position, self.run.start.position, self.run.pose.heading)
        if self.run.remaining <= reserve:
            self.returning = True
        frontier = None if self.returning else self.planner.next_frontier(position, self.run.start.position, self.run.remaining, self.run.pose.heading)
        if frontier:
            path = frontier
        else:
            self.returning = True
            route = self.planner.shortest_path(position, self.run.start.position, self.run.pose.heading, True)
            if route is None:
                # A4-3: visited-only path is blocked; try any known path as fallback.
                route = self.planner.shortest_path(position, self.run.start.position, self.run.pose.heading, False)
            if route is None:
                # A4-3: no path exists at all — log critical and terminate after N retries.
                self._return_fail_count += 1
                self.log.write("return_impossible", position=position.key(), attempt=self._return_fail_count, durable=True)
                if self._return_fail_count >= 5:
                    self.log.write("return_aborted", position=position.key(), durable=True)
                    self.run.end()
                    return
                await asyncio.sleep(0.1)
                return
            self._return_fail_count = 0
            path = route[1]
        if not path:
            await self.mission.exit()
            return
        direction, target = path[0]
        quarters = (int(direction) - int(self.run.pose.heading)) % 4
        if quarters:
            delta = -90 if quarters == 3 else quarters * 90
            self.run.begin_intent({"action": "turn", "degrees": delta})
            await self.link.execute(MessageType.TURN, struct.pack("<h", delta), 8)
            await self.events.join()
            self.run.pose.heading = direction
            self.log.write("turn_done", heading=int(direction), degrees=delta)
            self.run.finish_intent()
            self._observation_after = time.monotonic()
            self._observation_generation = self._telemetry_generation + 2
            return
        self.target = target
        self.transition_delta = 0
        self._move_features.clear()
        self.run.begin_intent({"action": "move", "target": target.key()})
        try:
            await self.link.execute(MessageType.MOVE_TILE, struct.pack("<Bhhh", 1, target.x, target.y, target.z), 20)
            await self.events.join()
        except RuntimeError:
            await self.events.join()
            if self.run.world.cell(target).floor != Floor.BLACK:
                raise
        finally:
            self.target = None
            self.run.finish_intent()
            self._observation_after = time.monotonic()
            self._observation_generation = self._telemetry_generation + 2
        await asyncio.sleep(0.04)
