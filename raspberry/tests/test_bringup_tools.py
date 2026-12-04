from pathlib import Path
import importlib.util
import subprocess
import sys


def _load_i2c_module():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("i2c_scan_run", root / "tools" / "i2c_scan" / "run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["i2c_scan_run"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_i2c_scan_analyzer_identifies_expected_schematic_channels(tmp_path):
    mod = _load_i2c_module()
    log = [
        "I2C_SCAN_START clock_hz=100000",
        "MAIN_BUS addr=0x70 dev=TCA9548A",
        "CH=0 CONN=CN1 ADDR=0x29 DEV=VL53L1X",
        "CH=1 CONN=CN3 ADDR=0x29 DEV=VL53L1X",
        "CH=2 CONN=CN2 ADDR=0x29 DEV=VL53L1X",
        "CH=3 CONN=CN5 ADDR=0x39 DEV=APDS9960",
        "CH=6 CONN=U1_MPU6050 ADDR=0x68 DEV=MPU6050",
        "SCAN_DONE",
    ]
    report = mod.analyze_scan_lines(log)
    assert report.warnings == []
    assert report.mux_channels[1] == [("CN3", "0x29", "VL53L1X")]
    assert report.mux_channels[3] == [("CN5", "0x39", "APDS9960")]
    assert any("{SensorKind::ToF, 0," in row and "CN1" in row for row in report.suggested_map)
    assert any("{SensorKind::Floor, 3, -1}" in row and "CN5" in row for row in report.suggested_map)

    log_file = tmp_path / "scan.log"
    log_file.write_text("\n".join(log), encoding="utf-8")
    out = subprocess.check_output(
        [sys.executable, str(Path(__file__).resolve().parents[2] / "tools" / "i2c_scan" / "run.py"), "--analyze-log", str(log_file)],
        text=True,
    )
    assert "Report Scansione I2C Kirbyborg" in out
    assert "CN5" in out


def test_i2c_scan_analyzer_warns_on_missing_mux_imu_and_ch7():
    mod = _load_i2c_module()
    report = mod.analyze_scan_lines([
        "CH=7 CONN=NC ADDR=0x29 DEV=VL53L1X",
    ])
    assert len(report.warnings) == 3
