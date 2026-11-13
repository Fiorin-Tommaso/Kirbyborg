import argparse
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description="Compile isolated bench firmware; never use during a scoring run")
parser.add_argument("environment", choices=["i2c_scan", "motor_test", "sensor_test", "servo_test", "led_test", "calibration"])
parser.add_argument("--upload", action="store_true", help="Upload only after pinout verification and with wheels raised")
arguments = parser.parse_args()
command = [sys.executable, "-m", "platformio", "run", "-d", str(Path(__file__).resolve().parents[1] / "firmware"), "-e", arguments.environment]
if arguments.upload:
    command.extend(["--target", "upload"])
raise SystemExit(subprocess.call(command))
