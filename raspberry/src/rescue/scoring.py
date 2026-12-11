"""RoboCupJunior Rescue Maze 2027 score estimation and award deduplication."""
from __future__ import annotations

from .run_state import RunState

COLOR_VALUES = {"black": -2, "red": -1, "yellow": 0, "green": 1, "blue": 2}
HEALTH_BY_SUM = {2: "harmed", 1: "stable", 0: "unharmed"}
KIT_REQUIREMENTS = {"harmed": 2, "stable": 1, "unharmed": 0}


def cognitive_health(colors: list[str]) -> str | None:
    if len(colors) != 5 or any(color not in COLOR_VALUES for color in colors):
        return None
    return HEALTH_BY_SUM.get(sum(COLOR_VALUES[color] for color in colors))


def blue_points(visits: int) -> int:
    return 0 if visits <= 0 else max(0, 30 - 10 * (visits - 1))


def kit_points(health: str, count: int, identified: bool = True) -> int:
    if not identified:
        return 0
    allowed = min(KIT_REQUIREMENTS[health], max(0, count))
    return 30 if allowed == 2 else 10 if allowed == 1 else 0


class Scoring:
    def __init__(self, run: RunState):
        self.run = run

    def identify(self, identity: str, kind: str, health: str, floating: bool | None) -> bool:
        if kind not in ("smiley", "cognitive") or health not in KIT_REQUIREMENTS:
            raise ValueError("Invalid victim")
        if identity in self.run.ledger["victims"]:
            return False
        self.run.ledger["victims"][identity] = {"kind": kind, "health": health, "floating": floating}
        self.run.save()
        return True

    def misidentify(self, reason: str = "") -> None:
        """Record a misidentification penalty (-5 pts, rule 5.6.14)."""
        self.run.ledger["misidentifications"] += 1
        self.run.save()

    def deployed(self, identity: str, count: int) -> None:
        if identity not in self.run.ledger["victims"] or count <= 0:
            return
        maximum = KIT_REQUIREMENTS[self.run.ledger["victims"][identity]["health"]]
        self.run.ledger["kits"][identity] = min(maximum, self.run.ledger["kits"].get(identity, 0) + count)
        self.run.save()

    def unique(self, category: str, identity: str) -> bool:
        if category not in ("checkpoints", "bumps", "ramps", "stairs"):
            raise ValueError("Invalid scoring category")
        entries = self.run.ledger[category]
        if identity in entries:
            return False
        entries.append(identity)
        self.run.save()
        return True

    def blue_visit(self, identity: str) -> None:
        self.run.ledger["blue"][identity] = self.run.ledger["blue"].get(identity, 0) + 1
        self.run.save()

    def reclassify(self, classification) -> None:
        positions = {position.key(): floating for position, floating in classification.items()}
        changed = False
        for identity, victim in self.run.ledger["victims"].items():
            floating = positions.get(identity.split(":", 1)[0])
            if victim["floating"] != floating:
                victim["floating"] = floating
                changed = True
        if changed:
            self.run.save()

    def estimate(self, sbv_counts_revisited_tiles: bool = True) -> dict:
        ledger = self.run.ledger
        victim_points = sum(
            (10 if v["kind"] == "cognitive" else 5) * (3 if v["floating"] is True else 1)
            for v in ledger["victims"].values()
        )
        kits = sum(
            kit_points(ledger["victims"][key]["health"], value)
            for key, value in ledger["kits"].items()
        )
        svi = len(ledger["victims"])
        srd = sum(ledger["kits"].values())
        # A2-2: SBV = number of *distinct* blue tiles visited successfully at least once.
        # sbv_counts_revisited_tiles=True (default, most natural interpretation):
        #   SBV = len(blue) — a tile counts once regardless of revisite.
        # sbv_counts_revisited_tiles=False (strict variant for comparison):
        #   SBV = count of tiles visited exactly once (old incorrect behaviour).
        # NOTE: the correct interpretation is an open question (see OPEN_QUESTIONS.md);
        # the default is the most natural reading of the regulation's wording.
        if sbv_counts_revisited_tiles:
            sbv = len(ledger["blue"])
        else:
            sbv = sum(visits == 1 for visits in ledger["blue"].values())
        ssn, srn = len(ledger["stairs"]), len(ledger["ramps"])
        base = (
            victim_points
            + kits
            + sum(blue_points(v) for v in ledger["blue"].values())
            + len(ledger["checkpoints"]) * 10
            + len(ledger["bumps"]) * 5
            + (ssn + srn) * 10
        )
        reliability = max(0, svi * 10 + srd * 10 + sbv * 10 - self.run.lop_count * 15)
        exit_bonus = svi * 10 + sbv * 10 + ssn * 5 + srn * 5 if ledger["exit"] else 0
        return {"base": base, "reliability": reliability, "exit_bonus": exit_bonus,
                "total": max(0, base + reliability + exit_bonus - ledger["misidentifications"] * 5),
                "classification_provisional": any(v["floating"] is None for v in ledger["victims"].values())}
