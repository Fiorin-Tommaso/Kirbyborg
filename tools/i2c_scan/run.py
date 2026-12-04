from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

EXPECTED_CONNECTOR_BY_CH = {
    0: "CN1",
    1: "CN3",
    2: "CN2",
    3: "CN5",
    4: "CN6",
    5: "CN4",
    6: "U1_MPU6050",
    7: "NC",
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
    main_devices: list[tuple[str, str]] = []
    mux_channels: dict[int, list[tuple[str, str, str]]] = {}
    nack_channels: list[int] = []
    warnings: list[str] = []

    for raw in lines:
        line = raw.strip()
        if m := MAIN_LINE_RE.match(line):
            main_devices.append((m.group(1).lower(), m.group(2)))
        elif m := CH_LINE_RE.match(line):
            ch = int(m.group(1))
            conn = m.group(2)
            addr = m.group(3).lower()
            dev = m.group(4)
            mux_channels.setdefault(ch, []).append((conn, addr, dev))
        elif line.startswith("MUX_NACK ch="):
            nack_channels.append(int(line.split("=", 1)[1]))

    if not any(dev == "TCA9548A" for _, dev in main_devices):
        warnings.append("TCA9548A non rilevato sul bus principale (verificare 0x70 e RN1/RN2).")

    ch6 = mux_channels.get(6, [])
    if not any(dev == "MPU6050" for _, _, dev in ch6):
        warnings.append("MPU6050 non rilevata su ch6 (U1_MPU6050, atteso 0x68).")

    if 7 in mux_channels:
        warnings.append("Rilevato dispositivo inatteso su ch7 (non connesso sullo schema 2026-11-13).")

    for ch in range(6):
        entries = mux_channels.get(ch, [])
        if len(entries) > 1:
            warnings.append(f"Canale {ch} ({EXPECTED_CONNECTOR_BY_CH[ch]}) ha {len(entries)} indirizzi: verificare conflitto I2C.")

    suggested_map: list[str] = []
    for ch in range(6):
        entries = mux_channels.get(ch, [])
        conn = EXPECTED_CONNECTOR_BY_CH[ch]
        if not entries:
            suggested_map.append(f"{{SensorKind::Disabled, {ch}, -1}},  // {conn}: nessun dispositivo")
        else:
            _, addr, dev = entries[0]
            if dev == "VL53L1X":
                suggested_map.append(f"{{SensorKind::ToF, {ch}, /* TODO_DIR */ -1}},  // {conn} ({addr})")
            elif dev == "APDS9960":
                suggested_map.append(f"{{SensorKind::Floor, {ch}, -1}},  // {conn} ({addr})")
            else:
                suggested_map.append(f"{{SensorKind::Disabled, {ch}, -1}},  // {conn} ({addr} {dev}: tipo ignoto)")

    return I2cScanReport(
        main_devices=main_devices,
        mux_channels=mux_channels,
        nack_channels=nack_channels,
        warnings=warnings,
        suggested_map=suggested_map,
    )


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
    out.append("Proposta TODO_SENSOR_CHANNEL_MAP (compilare direzioni 0=N,1=E,2=S,3=W):")
    out.extend(f"  {row}" for row in report.suggested_map)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="I2C scan bring-up wrapper and log analyzer")
    parser.add_argument("--analyze-log", default="", help="Analyze a captured i2c_scan serial log without running PlatformIO")
    args, unknown = parser.parse_known_args(argv)

    if args.analyze_log:
        lines = Path(args.analyze_log).read_text(encoding="utf-8").splitlines()
        report = analyze_scan_lines(lines)
        print(format_report(report))
        return 0

    return subprocess.call([sys.executable, str(Path(__file__).resolve().parents[1] / "run_bringup.py"), "i2c_scan", *unknown])


if __name__ == "__main__":
    raise SystemExit(main())
