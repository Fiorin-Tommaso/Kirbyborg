from __future__ import annotations

from .protocol_gen import MessageType
from .run_state import RunPhase, RunState
from .scoring import KIT_REQUIREMENTS, Scoring
from .world_map import Floor, Victim


class Mission:
    def __init__(self, run: RunState, link, confidence: float = 0.75, allowed_sides=(0,), max_distance_mm: int = 150):
        self.run, self.link = run, link
        self.scoring = Scoring(run)
        self.confidence, self.allowed_sides, self.max_distance_mm = confidence, allowed_sides, max_distance_mm

    async def action(self, kind: MessageType, payload: bytes = b"", timeout: float = 30) -> None:
        sequence = await self.link.command(kind, payload)
        await self.link.wait_done(sequence, timeout)

    async def rescue(self, identity: str, victim: Victim, distance_mm: float, floating: bool | None) -> bool:
        cell = self.run.world.cell(self.run.pose.position)
        if self.run.phase != RunPhase.RUNNING or self.run.link_lost or victim.confidence < self.confidence or not 0 < distance_mm <= self.max_distance_mm:
            return False
        if cell.floor in (Floor.BLACK, Floor.SILVER, Floor.BLUE, Floor.RED) or cell.ramp or cell.stairs or cell.speedbump or cell.obstacle:
            return False
        if self.run.remaining < 7:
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
        if self.run.pose.position != self.run.start.position or self.run.remaining < 5 or self.run.phase != RunPhase.RUNNING:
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
