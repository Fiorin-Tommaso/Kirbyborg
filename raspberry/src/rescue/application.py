"""Asynchronous Raspberry Pi mission controller, restore state machine, and exploration loop."""
from __future__ import annotations

import asyncio
import struct
import time

from .diagnostics import health_summary, missing_sensors
from .exploration import Planner
from .localization import heading_candidates, median_tof, observed_walls, safe_disambiguation, wall_thresholds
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
        self.mission = Mission(
            run, link, config["vision"]["confidence_threshold"],
            config["dispenser"]["sides"], config["safety"]["victim_max_distance_mm"],
            config=config,
        )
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
        self._disambiguate_candidates: set[Heading] = set()
        self._wall_thresholds = wall_thresholds(config)
        self._detector = None
        self._mega_wait_logged = None
        self._last_health = 0.0
        self._health_period = float(config.get("diagnostics", {}).get("health_log_s", 1.0))
        self._missing_logged: set[str] | None = None
        self._link_was_lost = False
        self._health_grace_until = 0.0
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
                if self.run.link_lost != self._link_was_lost:
                    self.log.write("link_lost" if self.run.link_lost else "link_restored", durable=True)
                    self._link_was_lost = self.run.link_lost
                if self.run.link_lost:
                    self._disconnect_since = self._disconnect_since or time.monotonic()
                    if time.monotonic() - self._disconnect_since >= self.config["serial"]["reconnect_delay_s"]:
                        self.run.interrupt()
                        raise LinkLostError("Reconnect required; physical recovery remains mandatory")
                else:
                    self._disconnect_since = None
                ready_to_disambiguate = (
                    not self.run.link_lost and self._restored
                    and self.run.phase == RunPhase.RESTORING
                    and self.run.pose.heading is None
                    and self._button_pending and self._disambiguate_candidates
                )
                if ready_to_disambiguate:
                    await asyncio.wait_for(self._disambiguate(), self.run.remaining)
                    continue
                waiting_to_run = (
                    self.run.link_lost or self.run.phase != RunPhase.RUNNING
                    or not self._restored or self.run.pose.heading is None
                )
                if waiting_to_run or not self._mega_ready():
                    await asyncio.sleep(0.02)
                    continue
                if time.monotonic() - self._last_save >= self.config["runtime"]["periodic_save_s"]:
                    self.run.save()
                    self._last_save = time.monotonic()
                try:
                    await asyncio.wait_for(self._step(), self.run.remaining)
                except (LinkLostError, OSError, RuntimeError, asyncio.TimeoutError) as error:
                    self.log.write(
                        "action_failed", error=str(error), reason=getattr(error, "name", None),
                        command=getattr(error, "command", None), durable=True,
                    )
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

    def _log_health(self) -> None:
        """Periodic `health` record plus an immediate `sensor_change` when a sensor drops or returns."""
        if time.monotonic() < self._health_grace_until:
            return
        missing = set(missing_sensors(self.telemetry["valid"]))
        if self._missing_logged is not None and missing != self._missing_logged:
            self.log.write(
                "sensor_change", lost=sorted(missing - self._missing_logged),
                returned=sorted(self._missing_logged - missing), durable=True,
            )
        self._missing_logged = missing
        now = time.monotonic()
        if self._health_period > 0 and now - self._last_health >= self._health_period:
            self._last_health = now
            self.log.write("health", **health_summary(self.telemetry))

    def _mega_ready(self) -> bool:
        """True when the Mega can accept motion: gyro calibrated, speeds measured, IMU axes ok."""
        telemetry = self.telemetry
        if not telemetry:
            return False
        status = telemetry.get("status", 0)
        reason = None
        if status & 0x08:
            reason = "gyro_calibrating"
        elif not status & 0x02:
            reason = "mega_motion_not_calibrated"
        elif not status & 0x04:
            reason = "mega_imu_axes_wrong"
        if reason and reason != self._mega_wait_logged:
            self.log.write("waiting_for_mega", reason=reason, durable=True)
        self._mega_wait_logged = reason
        return reason is None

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
                    # Sensors need ~2 s after a Mega boot to start ranging: no sensor_change noise.
                    self._missing_logged = None
                    self._health_grace_until = time.monotonic() + 3.0
                    self._button_pending = False
                    self._restored = False
                    self._disambiguate_candidates.clear()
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
                    self.telemetry = {
                        "tof": list(values[:4]), "yaw": values[4] / 100,
                        "pitch": values[5] / 100, "roll": values[6] / 100,
                        "floor": Floor(values[7]), "current": values[8] / 1000,
                        "valid": values[9], "free_ram": values[10],
                        "started": bool(values[12]), "stopped": bool(values[13]),
                        "status": values[14], "hardware": bool(values[14] & 0x01),
                        "motion_calibrated": bool(values[14] & 0x02), "imu_ok": bool(values[14] & 0x04),
                        "calibrating": bool(values[14] & 0x08), "sensors_ok": bool(values[14] & 0x10),
                        "floor_rgbc": list(values[15:19]),
                        "received": time.monotonic(),
                    }
                    self._log_health()
                elif frame.message_type == MessageType.BUTTON_PRESSED:
                    self._button_pending = True
                    if self._restored and self.run.pose.heading is not None:
                        self.run.button()
                        self._button_pending = False
                        self.log.write("button", phase=self.run.phase.value, durable=True)
                elif frame.message_type == MessageType.EVENT:
                    await self._event(frame.payload)
                elif frame.message_type == MessageType.LOG:
                    self.log.write("firmware_log", text=frame.payload.decode("utf-8", "replace"), durable=True)
            except (ValueError, RuntimeError) as error:
                self.log.write("invalid_event", error=str(error), durable=True)
            finally:
                self.events.task_done()

    async def _collect_median_tof(self, max_samples: int, interval_s: float) -> list[int] | None:
        """Collect fresh ToF frames and return per-channel median."""
        samples: list[list[int]] = []
        last_gen = -1
        for _ in range(max_samples * 3):
            if self.telemetry and time.monotonic() - self.telemetry["received"] < 0.3:
                if self._telemetry_generation != last_gen:
                    last_gen = self._telemetry_generation
                    samples.append(list(self.telemetry["tof"]))
                    if len(samples) >= max_samples:
                        break
            await asyncio.sleep(interval_s)
        if not samples:
            return None
        return median_tof(samples)

    async def _restore(self, epoch: int):
        async with self.restore_lock:
            try:
                if epoch != self._boot_epoch or self.run.phase == RunPhase.ENDED:
                    return
                await self.link.restore(self.run.restore_stream())
                if epoch != self._boot_epoch:
                    return
                self.run.restore_ready()
                safety = self.config.get("safety", {})
                wall_threshold = self._wall_thresholds
                wait_samples = int(safety.get("restore_wait_samples", 15))
                sample_interval = float(safety.get("restore_sample_interval_s", 0.04))
                policy = safety.get("unknown_heading_policy", "auto")
                if self.run.pose.heading is None:
                    samples: list[list[int]] = []
                    candidates: set[Heading] = set()
                    last_gen = -1
                    for _ in range(wait_samples * 3):
                        if self.telemetry and time.monotonic() - self.telemetry["received"] < 0.3:
                            if self._telemetry_generation != last_gen:
                                last_gen = self._telemetry_generation
                                samples.append(list(self.telemetry["tof"]))
                            med = median_tof(samples)
                            candidates = heading_candidates(
                                self.run.world,
                                self.run.checkpoint,
                                observed_walls(med, wall_threshold),
                            )
                            if len(candidates) == 1 and len(samples) >= min(3, wait_samples):
                                self.run.pose.heading = next(iter(candidates))
                                break
                            if len(samples) >= wait_samples:
                                break
                        await asyncio.sleep(sample_interval)
                    if self.run.pose.heading is None:
                        if policy == "auto" and len(candidates) > 1:
                            self._disambiguate_candidates = set(candidates)
                            self._restored = True
                            self.log.write(
                                "heading_ambiguous_awaiting_button",
                                candidates=sorted(int(c) for c in candidates),
                                durable=True,
                            )
                            return
                        self.log.write(
                            "heading_ambiguous",
                            candidates=sorted(int(c) for c in candidates),
                            durable=True,
                        )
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

    def _filter_disambiguation_candidates(
        self, candidates: set[Heading], checkpoint: Position,
        relative: int, med_next: list[int] | None, wall_threshold: list[int] | int,
    ) -> set[Heading]:
        """Keep candidate headings whose adjacent cell matches the observed walls."""
        if med_next is None:
            return set()
        obs_next = observed_walls(med_next, wall_threshold)
        surviving: set[Heading] = set()
        for h in candidates:
            h_moved = h.turn(relative)
            target_h = self.run.world.destination(checkpoint, h_moved)
            known = self.run.world.cell(target_h).walls
            matches = all(
                obs_next[s] == Wall.UNKNOWN
                or known[(s + int(h_moved)) % 4] == Wall.UNKNOWN
                or obs_next[s] == known[(s + int(h_moved)) % 4]
                for s in range(4)
            )
            if matches:
                surviving.add(h)
        return surviving

    async def _disambiguate(self) -> None:
        """Execute post-button safe step-out/return disambiguation for ambiguous LoP heading."""
        candidates = set(self._disambiguate_candidates)
        checkpoint = self.run.checkpoint
        wall_threshold = self._wall_thresholds
        relative = safe_disambiguation(self.run.world, checkpoint, candidates)
        if relative is None:
            self._disambiguate_candidates.clear()
            self._button_pending = False
            self.log.write("heading_disambiguation_unsafe", candidates=sorted(int(c) for c in candidates), durable=True)
            return
        provisional = min(candidates, key=int)
        await self.link.execute(MessageType.CONFIG_SET, bytes([0, int(provisional)]))
        if relative:
            delta = -90 if relative == 3 else relative * 90
            await self.link.execute(MessageType.TURN, struct.pack("<h", delta), 8)
            await self.events.join()
        prov_target = self.run.world.destination(checkpoint, provisional.turn(relative))
        self.target = None
        move_cmd = struct.pack("<Bhhh", 1, prov_target.x, prov_target.y, prov_target.z)
        await self.link.execute(MessageType.MOVE_TILE, move_cmd, 20)
        await self.events.join()
        med_next = await self._collect_median_tof(5, 0.03)
        surviving = self._filter_disambiguation_candidates(
            candidates, checkpoint, relative, med_next, wall_threshold
        )
        # Return along the exact reversed safe path back to the checkpoint.
        await self.link.execute(MessageType.TURN, struct.pack("<h", 180), 8)
        await self.events.join()
        ret_cmd = struct.pack("<Bhhh", 1, checkpoint.x, checkpoint.y, checkpoint.z)
        await self.link.execute(MessageType.MOVE_TILE, ret_cmd, 20)
        await self.events.join()
        self._disambiguate_candidates.clear()
        self._button_pending = False
        if len(surviving) == 1:
            final_heading = next(iter(surviving)).turn(relative + 2)
            await self.link.execute(MessageType.CONFIG_SET, bytes([0, int(final_heading)]))
            self.run.pose = Pose(checkpoint, final_heading)
            self.run.button()
            self._observation_after = time.monotonic()
            self._observation_generation = self._telemetry_generation + 2
            self.log.write("heading_disambiguated", position=checkpoint.key(), heading=int(final_heading), durable=True)
            return
        self.log.write("heading_disambiguation_ambiguous", surviving=sorted(int(c) for c in surviving), durable=True)

    def _observe(self):
        if not self.telemetry or time.monotonic() - self.telemetry["received"] > 0.3:
            return
        if self.telemetry["valid"] & 3 != 3:
            return
        position, heading = self.run.pose.position, self.run.pose.heading
        wall_threshold = self._wall_thresholds
        self.log.write("observation", position=position.key(), heading=int(heading), tof=self.telemetry["tof"])
        for relative, wall in enumerate(observed_walls(self.telemetry["tof"], wall_threshold)):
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
            if self._detector is None:
                from .vision.detector import VictimDetector
                vision_cfg = self.config["vision"]
                self._detector = VictimDetector(vision_cfg["confidence_threshold"], vision_cfg["color_calibration"])
            detector = self._detector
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
                    default_victim = Victim(
                        detection.kind, detection.health, dispenser_side, detection.confidence
                    )
                    victim = cell.victims.setdefault(side, default_victim)
                    victim.side = dispenser_side
                    victim.confidence = detection.confidence
                    detections.append((side, victim, distance))
        for side, victim, distance in detections:
            await self.mission.rescue(f"{position.key()}:{side}", victim, distance, classification.get(position))

    async def _select_next_path(self, position: Position):
        """Return next path to frontier or return-to-start route, or None if unreachable."""
        reserve = self.planner.return_reserve(position, self.run.start.position, self.run.pose.heading)
        if self.run.remaining <= reserve:
            self.returning = True
        frontier = None if self.returning else self.planner.next_frontier(
            position, self.run.start.position, self.run.remaining, self.run.pose.heading
        )
        if frontier:
            return frontier
        self.returning = True
        route = self.planner.shortest_path(position, self.run.start.position, self.run.pose.heading, True)
        if route is None:
            # A4-3: visited-only path is blocked; try any known path as fallback.
            route = self.planner.shortest_path(position, self.run.start.position, self.run.pose.heading, False)
        if route is None:
            self._return_fail_count += 1
            self.log.write(
                "return_impossible", position=position.key(),
                attempt=self._return_fail_count, durable=True,
            )
            if self._return_fail_count >= 5:
                self.log.write("return_aborted", position=position.key(), durable=True)
                self.run.end()
                return None
            await asyncio.sleep(0.1)
            return None
        self._return_fail_count = 0
        return route[1]

    async def _step(self):
        telemetry_ready = (
            self._telemetry_generation >= self._observation_generation
            and self.telemetry and self.telemetry["stopped"]
            and self.telemetry["received"] > self._observation_after
            and time.monotonic() - self.telemetry["received"] <= 0.3
        )
        if not telemetry_ready:
            await asyncio.sleep(0.03)
            return
        self._observe()
        await self._scan_victims()
        path = await self._select_next_path(self.run.pose.position)
        if path is None:
            return
        if not path:
            await self.mission.exit()
            return
        direction, target = path[0]
        quarters = (int(direction) - int(self.run.pose.heading)) % 4
        if quarters:
            # A U-turn is done as two 90 deg turns with a stop in between: the wall that was in
            # front passes in front of a side camera and gets scanned for victims.
            delta = -90 if quarters == 3 else 90
            direction = self.run.pose.heading.turn(delta // 90)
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
            cmd = struct.pack("<Bhhh", 1, target.x, target.y, target.z)
            await self.link.execute(MessageType.MOVE_TILE, cmd, 20)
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
