#!/usr/bin/env bash
# check_all.sh — Run all checks in sequence; exits non-zero on first failure.
# Usage: bash tools/check_all.sh
# Requires: python3 (>=3.11), pio (PlatformIO Core)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$SCRIPT_DIR")"

step() {
    echo ""
    echo "=== $1 ==="
    shift
    "$@"
    echo "OK"
}

step "generate_protocol.py" python3 "$ROOT/shared/generate_protocol.py"
step "generate_pins.py"     python3 "$ROOT/shared/generate_pins.py"
step "pytest"               python3 -m pytest "$ROOT/raspberry/tests" -v --tb=short
step "pio test native"      pio test -d "$ROOT/firmware" -e native
step "pio build mega"       pio run  -d "$ROOT/firmware" -e megaatmega2560
step "pio build bringups"   pio run  -d "$ROOT/firmware" -e i2c_scan -e motor_test -e sensor_test -e servo_test -e led_test -e calibration

echo ""
echo "=== All checks passed ==="
