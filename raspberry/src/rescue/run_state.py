"""Authoritative run state machine, monotonic game timer, and LoP snapshot stream."""
from __future__ import annotations

from enum import Enum
import time
import uuid

from .persistence import Persistence, canonical_json
from .world_map import Floor, Pose, Position, WorldMap


class RunPhase(str, Enum):
    IDLE = "IDLE"
    ARMED = "ARMED"
    RUNNING = "RUNNING"
    LOP_WAIT = "LOP_WAIT"
    RESTORING = "RESTORING"
    ENDED = "ENDED"


class RunState:
    def __init__(self, world: WorldMap, start: Pose, store: Persistence, kits: int = 0, duration: float = 480):
        self.world, self.pose, self.start, self.store = world, start, Pose.from_dict(start.to_dict()), store
        self.phase = RunPhase.IDLE
        self.run_id = str(uuid.uuid4())
        self.checkpoint = start.position
        self.checkpoint_revision = 0
        self.kits_remaining = kits
        self.lop_count = 0
        self.duration = duration
        self.game_started_at: float | None = None
        self.elapsed_saved = 0.0
        self.last_boot_counter: int | None = None
        self.link_lost = False
        self.active_intent: dict | None = None
        self.ledger: dict = {
            "victims": {}, "kits": {}, "blue": {}, "checkpoints": [],
            "bumps": [], "ramps": [], "stairs": [], "misidentifications": 0, "exit": False,
        }

    @property
    def elapsed(self) -> float:
        if self.game_started_at is None:
            return self.elapsed_saved
        # Use monotonic clock so NTP jumps cannot shrink or extend the run.
        return max(self.elapsed_saved, time.monotonic() - self.game_started_at)

    @property
    def remaining(self) -> float:
        return max(0, self.duration - self.elapsed)

    def arm(self, game_started_at: float | None = None) -> None:
        if self.phase != RunPhase.IDLE:
            raise RuntimeError("New run may only arm from IDLE")
        # Always store a monotonic timestamp so elapsed is immune to NTP/RTC jumps.
        self.game_started_at = time.monotonic() if game_started_at is None else game_started_at
        self.phase = RunPhase.ARMED
        self.save()

    def button(self) -> None:
        if self.remaining <= 0:
            self.end()
            return
        if self.phase == RunPhase.ARMED:
            self.phase = RunPhase.RUNNING
        elif self.phase == RunPhase.RESTORING and self.pose.heading is not None:
            self.phase = RunPhase.RUNNING
        self.save()

    def boot(self, counter: int) -> bool:
        if self.last_boot_counter == counter:
            return False
        self.last_boot_counter = counter
        if self.phase in (RunPhase.RUNNING, RunPhase.LOP_WAIT, RunPhase.RESTORING):
            if self.phase == RunPhase.RUNNING:
                self.lop_count += 1
            self.phase = RunPhase.LOP_WAIT
            self.world.mark_post_checkpoint_unverified(self.checkpoint_revision)
            self.pose = Pose(self.checkpoint, None)
            self.active_intent = None
            self.save()
            return True
        self.save()
        return False

    def interrupt(self) -> None:
        if self.phase == RunPhase.RUNNING:
            self.lop_count += 1
        self.phase = RunPhase.LOP_WAIT
        self.world.mark_post_checkpoint_unverified(self.checkpoint_revision)
        self.pose = Pose(self.checkpoint, None)
        self.active_intent = None
        self.save()

    def restore_ready(self) -> None:
        if self.phase == RunPhase.LOP_WAIT:
            self.phase = RunPhase.RESTORING
        self.save()

    def visit(self, position: Position, floor: Floor) -> None:
        self.pose.position = position
        cell = self.world.visit(position, floor)
        if floor == Floor.SILVER:
            self.checkpoint = position
            self.checkpoint_revision = self.world.revision
            if position.key() not in self.ledger["checkpoints"]:
                self.ledger["checkpoints"].append(position.key())
            self.store.save(self.to_dict(), "checkpoint")
        self.save()

    def begin_intent(self, intent: dict) -> None:
        if self.active_intent is not None:
            raise RuntimeError("Only one physical action may be in flight")
        self.active_intent = intent
        self.save()

    def finish_intent(self) -> None:
        self.active_intent = None
        self.save()

    def end(self) -> None:
        self.elapsed_saved = self.elapsed
        self.phase = RunPhase.ENDED
        self.active_intent = None
        self.save()

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id, "phase": self.phase.value, "world": self.world.to_dict(),
            "pose": self.pose.to_dict(), "start": self.start.to_dict(),
            "checkpoint": self.checkpoint.key(), "checkpoint_revision": self.checkpoint_revision,
            "kits_remaining": self.kits_remaining, "lop_count": self.lop_count, "duration": self.duration,
            "game_started_at": self.game_started_at, "elapsed_saved": self.elapsed,
            "last_boot_counter": self.last_boot_counter, "ledger": self.ledger,
            "active_intent": self.active_intent,
        }

    def save(self) -> None:
        self.store.save(self.to_dict())

    def restore_stream(self) -> bytes:
        return self.world.safety_envelope(self.pose, self.kits_remaining, canonical_json(self.to_dict()))

    @classmethod
    def load(cls, store: Persistence) -> RunState | None:
        data = store.load()
        if data is None:
            return None
        result = cls(
            WorldMap.from_dict(data["world"]), Pose.from_dict(data["start"]),
            store, data["kits_remaining"], data["duration"],
        )
        result.pose = Pose.from_dict(data["pose"])
        result.run_id = data["run_id"]
        result.phase = RunPhase(data["phase"])
        result.checkpoint = Position.parse(data["checkpoint"])
        restored_fields = (
            "checkpoint_revision", "lop_count", "game_started_at", "elapsed_saved",
            "last_boot_counter", "ledger", "active_intent",
        )
        for name in restored_fields:
            setattr(result, name, data[name])
        # Re-anchor monotonic start after process/Pi reboot using persisted elapsed_saved.
        if result.game_started_at is not None:
            result.game_started_at = time.monotonic() - result.elapsed_saved
        if result.active_intent is not None:
            result.active_intent = None
            result.phase = RunPhase.LOP_WAIT
            result.pose = Pose(result.checkpoint, None)
        return result
