from pathlib import Path
import subprocess
import sys

raise SystemExit(subprocess.call([sys.executable, str(Path(__file__).resolve().parents[1] / "run_bringup.py"), "sensor_test", *sys.argv[1:]]))
