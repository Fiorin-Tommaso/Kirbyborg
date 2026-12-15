"""Tests for the bench tools (I2C scan analyzer by Denis Gaspari, adapted to the final layout)."""
from pathlib import Path
import importlib.util
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def _load_i2c_module():
    spec = importlib.util.spec_from_file_location("i2c_scan_run", ROOT / "tools" / "i2c_scan" / "run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["i2c_scan_run"] = mod
    spec.loader.exec_module(mod)
    return mod


FULL_SCAN = [
    "I2C_SCAN_START clock_hz=100000",
    "MAIN_BUS addr=0x70 dev=TCA9548A",
    "CH=0 CONN=CN1 ADDR=0x29 DEV=VL53L1X ROLE=ToF_avanti_sx",
    "CH=1 CONN=CN3 ADDR=0x29 DEV=VL53L1X ROLE=ToF_destro",
    "CH=2 CONN=CN2 ADDR=0x29 DEV=VL53L1X ROLE=ToF_avanti_dx",
    "CH=3 CONN=CN5 ADDR=0x39 DEV=APDS9960 ROLE=colore_sx",
    "CH=4 CONN=CN6 ADDR=0x39 DEV=APDS9960 ROLE=colore_dx",
    "CH=5 CONN=CN4 ADDR=0x29 DEV=VL53L1X ROLE=ToF_sinistro",
    "CH=6 CONN=U1_MPU6050 ADDR=0x68 DEV=MPU6050 ROLE=IMU",
    "SCAN_DONE",
]


def test_i2c_scan_analyzer_accepts_final_layout(tmp_path):
    mod = _load_i2c_module()
    report = mod.analyze_scan_lines(FULL_SCAN)
    assert report.warnings == []
    assert report.mux_channels[1] == [("CN3", "0x29", "VL53L1X")]
    assert any("DIR_FRONT_LEFT" in row and "CN1" in row for row in report.suggested_map)
    assert any("FLOOR_RIGHT" in row and "CN6" in row for row in report.suggested_map)
    log_file = tmp_path / "scan.log"
    log_file.write_text("\n".join(FULL_SCAN), encoding="utf-8")
    out = subprocess.check_output(
        [sys.executable, str(ROOT / "tools" / "i2c_scan" / "run.py"), "--analyze-log", str(log_file)], text=True,
    )
    assert "Report Scansione I2C Kirbyborg" in out
    assert "conforme" in out


def test_i2c_scan_analyzer_reports_swapped_or_missing_sensors():
    mod = _load_i2c_module()
    swapped = [line.replace("CH=3 CONN=CN5 ADDR=0x39 DEV=APDS9960", "CH=3 CONN=CN5 ADDR=0x29 DEV=VL53L1X")
               for line in FULL_SCAN if "CH=6" not in line]
    report = mod.analyze_scan_lines(swapped)
    assert any("CN5: atteso APDS9960" in w for w in report.warnings)
    assert any("U1_MPU6050: atteso MPU6050" in w for w in report.warnings)
    assert any("Disabled, 3" in row for row in report.suggested_map)


def test_i2c_scan_analyzer_warns_on_missing_mux_and_ch7():
    mod = _load_i2c_module()
    report = mod.analyze_scan_lines(["CH=7 CONN=NC ADDR=0x29 DEV=VL53L1X"])
    assert any("TCA9548A" in w for w in report.warnings)
    assert any("ch7" in w for w in report.warnings)
