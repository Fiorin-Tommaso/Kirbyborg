"""Victim identification light sequencing and rescue kit deployment orchestration."""
from __future__ import annotations

from .protocol_gen import MessageType
from .run_state import RunPhase, RunState
from .scoring import KIT_REQUIREMENTS, Scoring
from .world_map import Floor, Victim

# Default safety margins (seconds).  Override via config["safety"]["*"].
_IDENTIFICATION_S = 5.2  # regulation: 5 s consecutive + margin
_IDENTIFICATION_MARGIN_S = 0.2
_KIT_DEPLOY_S = 0.9      # servo release (450 ms) + return (450 ms)
_SERIAL_LATENCY_S = 0.3  # Pi→Mega round-trip overhead


def _rescue_threshold_s(victim: Victim, cfg: dict | None = None) -> float:
    """Minimum remaining time (s) before we may start a rescue sequence.

    Formula: identification_duration + margin + kits_needed * deploy_time + serial.
    Depends on victim health so a 'harmed' victim (2 kits) needs ~12 s whereas
    'unharmed' (0 kits) only needs ~6 s.
    """
    safety = (cfg or {}).get("safety", {})
    id_s = safety.get("victim_identification_s", _IDENTIFICATION_S)
    margin_s = safety.get("victim_identification_margin_s", _IDENTIFICATION_MARGIN_S)
    kit_s = safety.get("kit_deploy_s", _KIT_DEPLOY_S)
    serial_s = safety.get("serial_latency_s", _SERIAL_LATENCY_S)
    kits_needed = KIT_REQUIREMENTS.get(victim.health, 0)
    return id_s + margin_s + kits_needed * kit_s + serial_s


class Mission:
    def __init__(self, run: RunState, link, confidence: float = 0.75, allowed_sides=(0,),
                 max_distance_mm: int = 150, config: dict | None = None):
        self.run, self.link = run, link
        self.scoring = Scoring(run)
        self.confidence, self.allowed_sides, self.max_distance_mm = confidence, allowed_sides, max_distance_mm
        self._config = config

    async def action(self, kind: MessageType, payload: bytes = b"", timeout: float = 30) -> None:
        sequence = await self.link.command(kind, payload)
        await self.link.wait_done(sequence, timeout)

    async def rescue(self, identity: str, victim: Victim, distance_mm: float, floating: bool | None) -> bool:
        cell = self.run.world.cell(self.run.pose.position)
        invalid_state = (
            self.run.phase != RunPhase.RUNNING
            or self.run.link_lost
            or victim.confidence < self.confidence
            or not 0 < distance_mm <= self.max_distance_mm
        )
        if invalid_state:
            return False
        blocked_cell = (
            cell.floor in (Floor.BLACK, Floor.SILVER, Floor.BLUE, Floor.RED)
            or cell.ramp or cell.stairs or cell.speedbump or cell.obstacle
        )
        if blocked_cell:
            return False
        # A2-7: threshold is calculated from the actual victim health (number of kits).
        # Old constant `7` was insufficient for harmed victims (needs ~10–12 s).
        threshold_s = _rescue_threshold_s(victim, self._config)
        if self.run.remaining < threshold_s:
            return False
        await self.action(MessageType.STOP)
        if not victim.identified:
            self.run.begin_intent({"action": "identify", "victim": identity})
            try:
                await self.action(MessageType.LED, bytes([2]), 8)
                if self.run.phase != RunPhase.RUNNING:
                    return False
                victim.identified = True
                self.scoring.identify(identity, victim.kind, victim.health, floating)
            finally:
                self.run.finish_intent()
        count = min(KIT_REQUIREMENTS[victim.health] - victim.kits_delivered, self.run.kits_remaining)
        if victim.deployment_uncertain or victim.side not in self.allowed_sides:
            return True
        for _ in range(max(0, count)):
            if self.run.remaining < 3 or self.run.phase != RunPhase.RUNNING:
                break
            victim.deployment_uncertain = True
            self.run.kits_remaining -= 1
            self.run.begin_intent({"action": "deploy", "victim": identity, "reserved": 1})
            try:
                await self.action(MessageType.DEPLOY_KIT, bytes([1, victim.side]), 8)
                victim.kits_delivered += 1
                victim.deployment_uncertain = False
                self.scoring.deployed(identity, 1)
            finally:
                self.run.finish_intent()
        self.run.save()
        return True

    async def exit(self) -> bool:
        if (
            self.run.pose.position != self.run.start.position
            or self.run.remaining < 5
            or self.run.phase != RunPhase.RUNNING
        ):
            return False
        await self.action(MessageType.STOP)
        self.run.begin_intent({"action": "exit"})
        try:
            await self.action(MessageType.LED, bytes([1]), 8)
            if self.run.phase != RunPhase.RUNNING:
                return False
            self.run.ledger["exit"] = True
            self.run.end()
            return True
        finally:
            self.run.finish_intent()
