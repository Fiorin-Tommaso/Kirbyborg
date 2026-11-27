#!/usr/bin/env pwsh
# check_all.ps1 — Run all checks in sequence; exits non-zero on first failure.
# Usage: powershell -ExecutionPolicy Bypass -File tools\check_all.ps1
# Requires: py (Python launcher), pio (PlatformIO Core)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path $PSScriptRoot -Parent

function Run-Step {
    param([string]$Label, [string]$Exe, [string[]]$Args, [string]$WorkDir = $Root)
    Write-Host ""
    Write-Host "=== $Label ===" -ForegroundColor Cyan
    Push-Location $WorkDir
    try {
        & $Exe @Args
        if ($LASTEXITCODE -ne 0) {
            Write-Host "FAILED: $Label (exit $LASTEXITCODE)" -ForegroundColor Red
            exit $LASTEXITCODE
        }
    } finally {
        Pop-Location
    }
    Write-Host "OK: $Label" -ForegroundColor Green
}

Run-Step "generate_protocol.py" py @("-3", "$Root\shared\generate_protocol.py")
Run-Step "generate_pins.py"     py @("-3", "$Root\shared\generate_pins.py")
Run-Step "pytest"               py @("-3", "-m", "pytest", "tests", "-v", "--tb=short") "$Root\raspberry"
Run-Step "pio test native"      "C:\Users\$Env:USERNAME\AppData\Roaming\Python\Python39\Scripts\pio.exe" @("test", "-d", "$Root\firmware", "-e", "native")
Run-Step "pio build mega"       "C:\Users\$Env:USERNAME\AppData\Roaming\Python\Python39\Scripts\pio.exe" @("run",  "-d", "$Root\firmware", "-e", "megaatmega2560")
Run-Step "pio build bringup envs" "C:\Users\$Env:USERNAME\AppData\Roaming\Python\Python39\Scripts\pio.exe" @("run",  "-d", "$Root\firmware", "-e", "i2c_scan", "-e", "motor_test", "-e", "sensor_test", "-e", "servo_test", "-e", "led_test", "-e", "calibration")

Write-Host ""
Write-Host "=== All checks passed ===" -ForegroundColor Green
