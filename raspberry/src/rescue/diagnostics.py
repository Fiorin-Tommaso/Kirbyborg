"""Human-readable diagnostics: Mega failure names, telemetry health summary, Italian log formatting.

Codes mirror shared/protocol.yaml (enums.failure / enums.event) and the telemetry bit layout in
firmware/src/main.cpp (validity byte 17, status_flags byte 23); tests keep them in sync.
"""
from __future__ import annotations

from datetime import datetime
import json

# enums.failure in shared/protocol.yaml -> (name, Italian explanation)
FAILURES = {
    0: ("none", "nessun errore"),
    1: ("unsafe", "movimento non sicuro (prerequisiti mancanti, collegamento perso o ostacolo)"),
    2: ("hardware_missing", "hardware mancante o disabilitato"),
    3: ("busy", "Mega occupato (calibrazione gyro in corso o comando già attivo)"),
    4: ("timeout", "tempo scaduto"),
    5: ("sensor_lost", "sensore perso o dati vecchi"),
    6: ("fault", "guasto driver motori o sovracorrente"),
    7: ("invalid_payload", "comando malformato"),
    8: ("restore_error", "errore nel ripristino della mappa"),
    9: ("run_locked", "run bloccata: comando non permesso durante la gara"),
    10: ("black", "tile nera davanti"),
    11: ("heading_unknown", "direzione sconosciuta"),
}

# Telemetry validity bits 2..7 = slots of TODO_SENSOR_CHANNEL_MAP (firmware/include/config.h).
SENSOR_SLOTS = [
    ("CN1", "ToF avanti-sx"), ("CN2", "ToF avanti-dx"), ("CN3", "ToF destro"),
    ("CN4", "ToF sinistro"), ("CN5", "colore sx"), ("CN6", "colore dx"),
]

STATUS_BITS = {
    0x01: "hardware", 0x02: "calibrato", 0x04: "imu_ok", 0x08: "gyro_in_calibrazione",
    0x10: "6_sensori_al_boot", 0x20: "guasto_driver", 0x40: "sovracorrente",
}


class MegaCommandError(RuntimeError):
    """A CMD_FAIL from the Mega, with the reason decoded."""

    def __init__(self, payload: bytes, command: str = ""):
        self.payload, self.command = bytes(payload), command
        self.sequence = payload[0] if payload else 0
        self.reason = payload[1] if len(payload) > 1 else 0
        self.name, self.description = FAILURES.get(self.reason, (f"code_{self.reason}", "errore sconosciuto"))
        where = f" {command}" if command else ""
        super().__init__(f"Mega command{where} failed: {self.name} ({self.description})")


def describe_failure(reason: int) -> str:
    name, description = FAILURES.get(reason, (f"code_{reason}", "errore sconosciuto"))
    return f"{name} ({description})"


def missing_sensors(validity: int) -> list[str]:
    """Connectors whose sensor did not answer recently, from the telemetry validity byte."""
    return [f"{cn} {role}" for index, (cn, role) in enumerate(SENSOR_SLOTS) if not validity & (1 << (index + 2))]


def status_names(status: int) -> list[str]:
    return [name for bit, name in STATUS_BITS.items() if status & bit]


def health_summary(telemetry: dict) -> dict:
    """Compact snapshot of a telemetry frame for the periodic `health` log event."""
    return {
        "tof": telemetry["tof"],
        "floor": telemetry["floor"].name,
        "yaw": round(telemetry["yaw"], 1),
        "pitch": round(telemetry["pitch"], 1),
        "current_a": round(telemetry["current"], 2),
        "imu": bool(telemetry["valid"] & 1),
        "missing": missing_sensors(telemetry["valid"]),
        "status": status_names(telemetry.get("status", 0)),
        "free_ram": telemetry["free_ram"],
        "started": telemetry["started"],
    }


# ---------------------------------------------------------------- formatting for `rescue log`

ERROR_EVENTS = {
    "action_failed", "restore_failed", "invalid_event", "return_aborted", "return_impossible",
    "wdrf_lop", "borf_lop", "wdrf_boot", "borf_boot", "link_lost", "heading_disambiguation_unsafe",
}
WARNING_EVENTS = {
    "lop", "stall", "black_avoided", "waiting_for_mega", "victim_distance_unreliable", "sensor_change",
    "heading_ambiguous", "heading_ambiguous_awaiting_button", "heading_disambiguation_ambiguous",
}
FIRMWARE_ERRORS = ("SENSORE_PERSO", "IMU_PERSA", "GUASTO_DRIVER", "SOVRACORRENTE", "I2C_SBLOCCATO", "NON_CALIBRATO")

DESCRIPTIONS = {
    "boot": "Mega avviato",
    "lop": "Mega riavviato: Lack of Progress",
    "wdrf_lop": "Mega riavviato dal WATCHDOG (programma bloccato)",
    "borf_lop": "Mega riavviato per CALO DI TENSIONE (batteria/regolatore)",
    "wdrf_boot": "avvio dopo WATCHDOG (programma bloccato)",
    "borf_boot": "avvio dopo CALO DI TENSIONE",
    "button": "pulsante premuto",
    "restore_completed": "mappa ripristinata sul Mega",
    "restore_failed": "ripristino mappa FALLITO",
    "action_failed": "comando FALLITO",
    "turn_done": "rotazione completata",
    "tile_entered": "entrato in tile",
    "observation": "muri osservati",
    "black_avoided": "tile nera evitata",
    "blue_wait_done": "sosta blu completata",
    "stall": "cingoli bloccati (stallo)",
    "snapshot": "checkpoint salvato",
    "waiting_for_mega": "in attesa del Mega",
    "health": "stato",
    "sensor_change": "sensori cambiati",
    "link_lost": "collegamento col Mega PERSO",
    "link_restored": "collegamento col Mega ripristinato",
    "firmware_log": "Mega dice",
    "controller_stopped": "controller fermato",
    "return_impossible": "ritorno alla partenza impossibile",
    "return_aborted": "ritorno abbandonato",
    "victim_distance_unreliable": "distanza vittima non affidabile",
    "invalid_event": "messaggio non valido dal Mega",
}


def level(record: dict) -> str:
    event = record.get("event", "")
    if event in ERROR_EVENTS:
        return "ERRORE"
    if event == "firmware_log" and str(record.get("text", "")).startswith(FIRMWARE_ERRORS):
        return "ERRORE"
    if event in WARNING_EVENTS:
        return "AVVISO"
    if event == "health" and (record.get("missing") or {"guasto_driver", "sovracorrente"} & set(record.get("status", []))):
        return "AVVISO"
    return "INFO"


def _details(record: dict) -> str:
    event = record.get("event")
    if event == "health":
        parts = [f"ToF {record.get('tof')}", f"pavimento {record.get('floor')}",
                 f"yaw {record.get('yaw')}", f"corrente {record.get('current_a')} A"]
        if record.get("missing"):
            parts.append("MANCANO: " + ", ".join(record["missing"]))
        if record.get("status"):
            parts.append("flag: " + ",".join(record["status"]))
        return " | ".join(parts)
    if event == "firmware_log":
        return str(record.get("text", ""))
    if event == "sensor_change":
        lost, back = record.get("lost") or [], record.get("returned") or []
        return "; ".join(filter(None, ["persi: " + ", ".join(lost) if lost else "",
                                       "tornati: " + ", ".join(back) if back else ""]))
    skip = {"timestamp", "event"}
    return " ".join(f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in record.items() if key not in skip)


def format_record(record: dict, color: bool = False) -> str:
    """One readable Italian line for an events.jsonl record."""
    stamp = record.get("timestamp", "")
    try:
        stamp = datetime.fromisoformat(stamp).astimezone().strftime("%H:%M:%S.%f")[:-3]
    except (TypeError, ValueError):
        pass
    kind = level(record)
    event = record.get("event", "?")
    text = f"{stamp}  {kind:<6}  {DESCRIPTIONS.get(event, event)}"
    details = _details(record)
    if details:
        text += f": {details}"
    if color:
        code = {"ERRORE": "31;1", "AVVISO": "33"}.get(kind)
        if code:
            text = f"\033[{code}m{text}\033[0m"
    return text
