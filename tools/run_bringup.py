from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import time


def monitor_serial(port: str, baud: int, timeout_s: float, send_cmd: str, log_path: Path | None) -> list[str]:
    import serial  # type: ignore

    lines: list[str] = []
    deadline = time.monotonic() + timeout_s
    with serial.Serial(port, baudrate=baud, timeout=0.25) as link:
        time.sleep(1.5)  # attesa reset DTR Arduino Mega
        if send_cmd:
            link.write(send_cmd.encode("ascii"))
            link.flush()
        while time.monotonic() < deadline:
            raw = link.readline()
            if not raw:
                continue
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            lines.append(text)
            print(text)
            if "SCAN_DONE" in text:
                break
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return lines


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Compile isolated bench firmware; never use during a scoring run")
    parser.add_argument("environment", choices=["i2c_scan", "motor_test", "sensor_test", "servo_test", "led_test", "calibration"])
    parser.add_argument("--upload", action="store_true", help="Upload only after pinout verification and with wheels raised")
    parser.add_argument("--monitor", action="store_true", help="Read serial bench output after build")
    parser.add_argument("--port", default="/dev/ttyACM0", help="Serial port for bench monitor or upload")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--send", default="", help="Optional single-char/string bench command to send over serial")
    parser.add_argument("--log-dir", default="", help="Optional directory to save dated bench serial logs")
    arguments = parser.parse_args(argv)

    env = os.environ.copy()
    local_pio = root / ".venv" / ".platformio"
    if local_pio.exists() and "PLATFORMIO_CORE_DIR" not in env:
        env["PLATFORMIO_CORE_DIR"] = str(local_pio)

    command = [sys.executable, "-m", "platformio", "run", "-d", str(root / "firmware"), "-e", arguments.environment]
    if arguments.upload:
        command.extend(["--target", "upload", "--upload-port", arguments.port])
    rc = subprocess.call(command, env=env)
    if rc != 0:
        return rc

    if arguments.monitor:
        log_path = None
        if arguments.log_dir:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
            log_path = Path(arguments.log_dir) / f"{arguments.environment}_{stamp}.log"
        monitor_serial(arguments.port, arguments.baud, arguments.timeout, arguments.send, log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
