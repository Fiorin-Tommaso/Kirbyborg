#pragma once

#include <stdint.h>
#include "pins.h"

namespace rescue::config {
// Granular subsystem hardware-confirmation flags (F1).
// Allows bench-testing sensors/IMU without enabling motors or unverified actuators.
constexpr bool HW_MUX_SENSORS_CONFIRMED = false;
constexpr bool HW_IMU_CONFIRMED = true;   // U1 MOD-MPU-6050 verified on mux channel 6
constexpr bool HW_MOTORS_CONFIRMED = false; // D2 unassigned, U3 VDD unconnected on schematic
constexpr bool HW_SERVO_CONFIRMED = false;
constexpr bool HW_LED_CONFIRMED = false;
constexpr bool HW_BUTTON_CONFIRMED = false;
constexpr bool HW_ENCODER_CONFIRMED = false;
constexpr bool HARDWARE_CONFIRMED =
    HW_MUX_SENSORS_CONFIRMED && HW_IMU_CONFIRMED && HW_MOTORS_CONFIRMED &&
    HW_SERVO_CONFIRMED && HW_LED_CONFIRMED && HW_BUTTON_CONFIRMED;
constexpr uint32_t SERIAL_BAUD = 115200;
constexpr uint32_t I2C_CLOCK_HZ = 400000;
constexpr uint32_t I2C_TIMEOUT_US = 3000;
constexpr uint16_t CONTROL_PERIOD_MS = 10;
constexpr uint16_t SENSOR_PERIOD_MS = 20;
constexpr uint16_t TELEMETRY_PERIOD_MS = 100;
constexpr uint16_t BUTTON_DEBOUNCE_MS = 40;
constexpr uint16_t BLUE_WAIT_MS = 5200;
constexpr uint16_t LIGHT_DURATION_MS = 5000;
// A2-3: add an explicit margin so the LED completes a full 5 s even with jitter.
// Total blink time = LIGHT_DURATION_MS + LIGHT_MARGIN_MS before the LED turns off.
constexpr uint16_t LIGHT_MARGIN_MS = 200;
constexpr uint16_t LIGHT_HALF_PERIOD_MS = 500;
constexpr uint16_t IMU_BIAS_SAMPLES = 150;
constexpr uint16_t TOF_BUDGET_MS = 20;
constexpr uint16_t SENSOR_STALE_MS = 300;
constexpr uint16_t TILE_MM = 280;
constexpr uint16_t MOTION_TIMEOUT_MS = 12000;
constexpr uint16_t TURN_TIMEOUT_MS = 5000;
constexpr uint16_t STALL_DURATION_MS = 500;
constexpr uint16_t SERVO_RELEASE_MS = 450;
constexpr uint16_t SERVO_HOME_MS = 450;
constexpr uint8_t SERVO_HOME_DEG = 10;
constexpr uint8_t SERVO_RELEASE_DEG = 90;
constexpr uint8_t MAX_SENSOR_COUNT = 6;
constexpr uint16_t MIRROR_CAPACITY = 512;
constexpr uint16_t RESTORE_MAX_STREAM_BYTES = 60000;
constexpr uint8_t TODO_TCA9548A_ADDRESS = 0x70;
constexpr uint8_t TODO_MPU6050_ADDRESS = 0x68;
// Verified on Schematic_Kirby_2026-11-13.pdf: U1 (MOD-MPU-6050) is on TCA9548A SD6/SC6.
constexpr int8_t TODO_IMU_BUS_CHANNEL = 6;
constexpr uint8_t TODO_KIT_CAPACITY = 0;
constexpr bool TODO_DISPENSER_BOTH_SIDES = false;
constexpr bool TODO_ENCODER_PRESENT = false;
constexpr bool TODO_SENSOR_MAP_CONFIRMED = HW_MUX_SENSORS_CONFIRMED;
constexpr bool TODO_GEOMETRY_CALIBRATED = false;
constexpr bool TODO_RAMP_CALIBRATED = false;

enum class SensorKind : uint8_t { Disabled, ToF, Floor };
struct SensorSlot { SensorKind kind; int8_t channel; int8_t direction; };
constexpr SensorSlot TODO_SENSOR_CHANNEL_MAP[MAX_SENSOR_COUNT] = {
    {SensorKind::Disabled, -1, -1}, {SensorKind::Disabled, -1, -1},
    {SensorKind::Disabled, -1, -1}, {SensorKind::Disabled, -1, -1},
    {SensorKind::Disabled, -1, -1}, {SensorKind::Disabled, -1, -1}
};

struct Calibration {
    float gyroBias = 0;
    float headingKp = 1.8f;
    float headingKi = 0.02f;
    float headingKd = 0.1f;
    float wallKp = 0.15f;
    float currentAmpsPerAdc = 0.01f;
    float maxCurrentAmps = 2.0f;
    float speedMmPerSecond = 70;
    float rampPitchDegrees = 10;
    float levelTransitionHeightMm = 0;
    float reverseSpeedMmPerSecond = 0;
    float turnToleranceDegrees = 3;
    float bumpAcceleration = 3;
    uint16_t floorBlackClear = 50;
    uint16_t floorSilverClear = 1500;
    uint16_t floorMinimumClear = 20;
    uint16_t obstacleStopMm = 65;
    uint16_t blackBrakeMarginMm = 50;
    uint8_t maxPwm = 80;
    uint8_t rampPwm = 65;
    uint8_t slewPwmPerTick = 3;
};
}
