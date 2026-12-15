"""I2C bring-up wrapper and log analyzer (based on Denis Gaspari's tool, feature/hardware-integration).

Usage:
  python tools/i2c_scan/run.py --upload --monitor --port COM5 --log-dir logs   # flash + read the scan
  python tools/i2c_scan/run.py --analyze-log logs/i2c_scan_XXXX.log           # check a saved scan
The expected layout is the one in docs/GUIDA_MONTAGGIO.md and firmware/include/config.h.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

# Mux channel -> connector on the PCB (from the schematic, the channel is NOT the CN number).
EXPECTED_CONNECTOR_BY_CH = {
    0: "CN1", 1: "CN3", 2: "CN2", 3: "CN5", 4: "CN6", 5: "CN4", 6: "U1_MPU6050", 7: "NC",
}
# Mux channel -> (device, role, firmware map row) decided for this robot.
EXPECTED_DEVICE_BY_CH = {
    0: ("VL53L1X", "ToF avanti-sinistra", "{SensorKind::ToF, 0, DIR_FRONT_LEFT}"),
    1: ("VL53L1X", "ToF lato destro", "{SensorKind::ToF, 1, 1}"),
    2: ("VL53L1X", "ToF avanti-destra", "{SensorKind::ToF, 2, DIR_FRONT_RIGHT}"),
    3: ("APDS9960", "colore sinistro", "{SensorKind::Floor, 3, FLOOR_LEFT}"),
    4: ("APDS9960", "colore destro", "{SensorKind::Floor, 4, FLOOR_RIGHT}"),
    5: ("VL53L1X", "ToF lato sinistro", "{SensorKind::ToF, 5, 3}"),
    6: ("MPU6050", "IMU", ""),
}

CH_LINE_RE = re.compile(r"^CH=(\d+)\s+CONN=(\S+)\s+ADDR=(0x[0-9A-Fa-f]+)\s+DEV=(\S+)")
MAIN_LINE_RE = re.compile(r"^MAIN_BUS\s+addr=(0x[0-9A-Fa-f]+)\s+dev=(\S+)")


@dataclass(frozen=True)
class I2cScanReport:
    main_devices: list[tuple[str, str]]
    mux_channels: dict[int, list[tuple[str, str, str]]]
    nack_channels: list[int]
    warnings: list[str]
    suggested_map: list[str]


def analyze_scan_lines(lines: list[str]) -> I2cScanReport:
    """Parse the i2c_scan bench output and compare it with the expected wiring."""
    main_devices: list[tuple[str, str]] = []
    mux_channels: dict[int, list[tuple[str, str, str]]] = {}
    nack_channels: list[int] = []
    warnings: list[str] = []
    for raw in lines:
        line = raw.strip()
        if m := MAIN_LINE_RE.match(line):
            main_devices.append((m.group(1).lower(), m.group(2)))
        elif m := CH_LINE_RE.match(line):
            mux_channels.setdefault(int(m.group(1)), []).append((m.group(2), m.group(3).lower(), m.group(4)))
        elif line.startswith("MUX_NACK ch="):
            nack_channels.append(int(line.split("=", 1)[1]))

    if not any(dev == "TCA9548A" for _, dev in main_devices):
        warnings.append("TCA9548A non rilevato sul bus principale (verificare +5V, A0-A2 a GND, RN1/RN2).")
    if 7 in mux_channels:
        warnings.append("Rilevato dispositivo inatteso su ch7 (non connesso sullo schema).")
    suggested_map: list[str] = []
    for ch, (device, role, row) in EXPECTED_DEVICE_BY_CH.items():
        conn = EXPECTED_CONNECTOR_BY_CH[ch]
        entries = mux_channels.get(ch, [])
        found = [dev for _, _, dev in entries]
        if len(entries) > 1:
            warnings.append(f"Canale {ch} ({conn}) ha {len(entries)} indirizzi: verificare conflitto I2C.")
        if device not in found:
            what = ", ".join(found) if found else "nessun dispositivo"
            warnings.append(f"{conn}: atteso {device} ({role}), trovato {what}.")
            if row:
                suggested_map.append(f"{{SensorKind::Disabled, {ch}, -1}},  // {conn}: {role} ASSENTE")
        elif row:
            suggested_map.append(f"{row},  // {conn}: {role} OK")
    return I2cScanReport(main_devices, mux_channels, nack_channels, warnings, suggested_map)


def format_report(report: I2cScanReport) -> str:
    out = ["=== Report Scansione I2C Kirbyborg ==="]
    out.append(f"Bus principale: {report.main_devices or 'nessun dispositivo'}")
    for ch in range(8):
        if ch in report.nack_channels:
            out.append(f"  ch{ch} ({EXPECTED_CONNECTOR_BY_CH[ch]}): MUX NACK")
        else:
            out.append(f"  ch{ch} ({EXPECTED_CONNECTOR_BY_CH[ch]}): {report.mux_channels.get(ch, 'vuoto')}")
    if report.warnings:
        out.append("Avvisi:")
        out.extend(f"  - {w}" for w in report.warnings)
    else:
        out.append("Cablaggio I2C conforme alla guida di montaggio.")
    out.append("TODO_SENSOR_CHANNEL_MAP corrispondente (firmware/include/config.h):")
    out.extend(f"  {row}" for row in report.suggested_map)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="I2C scan bring-up wrapper and log analyzer")
    parser.add_argument("--analyze-log", default="", help="Analyze a captured i2c_scan serial log")
    args, unknown = parser.parse_known_args(argv)
    if args.analyze_log:
        print(format_report(analyze_scan_lines(Path(args.analyze_log).read_text(encoding="utf-8").splitlines())))
        return 0
    runner = Path(__file__).resolve().parents[1] / "run_bringup.py"
    return subprocess.call([sys.executable, str(runner), "i2c_scan", *unknown])


if __name__ == "__main__":
    raise SystemExit(main())
