#pragma once

#include <stdint.h>
#include "pins.h"

namespace rescue::config {
// Subsystem enable flags. Wiring for every subsystem is fixed in docs/GUIDA_MONTAGGIO.md;
// follow the bench order there before the first run. Set a flag to false to isolate a part.
constexpr bool HW_MUX_SENSORS_CONFIRMED = true;
constexpr bool HW_IMU_CONFIRMED = true;     // U1 MOD-MPU-6050 on mux channel 6 (schematic)
constexpr bool HW_MOTORS_CONFIRMED = true;  // needs D2 -> pin 7 and U3 VDD -> +5V jumpers
constexpr bool HW_SERVO_CONFIRMED = true;
constexpr bool HW_LED_CONFIRMED = true;
constexpr bool HW_BUTTON_CONFIRMED = true;
constexpr bool HW_ENCODER_CONFIRMED = false;  // tracks without encoders
constexpr bool HARDWARE_CONFIRMED =
    HW_MUX_SENSORS_CONFIRMED && HW_IMU_CONFIRMED && HW_MOTORS_CONFIRMED &&
    HW_SERVO_CONFIRMED && HW_LED_CONFIRMED && HW_BUTTON_CONFIRMED;
constexpr uint32_t SERIAL_BAUD = 115200;
// 100 kHz: sensor cables leave the PCB, the slower clock is more tolerant of length and noise.
constexpr uint32_t I2C_CLOCK_HZ = 100000;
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
constexpr uint16_t MOTION_TIMEOUT_MS = 20000;
constexpr uint16_t TURN_TIMEOUT_MS = 5000;
constexpr uint16_t ALIGN_TIMEOUT_MS = 1500;
constexpr uint16_t STALL_DURATION_MS = 500;
constexpr uint16_t MOVE_STALL_MS = 1000;
constexpr uint16_t TURN_STALL_MS = 800;
constexpr uint16_t OVERCURRENT_MS = 200;
constexpr uint16_t SERVO_RELEASE_MS = 450;
constexpr uint16_t SERVO_HOME_MS = 450;
// One servo, pusher in the middle: home at 90 deg, pushes the kit out left or right.
constexpr uint8_t SERVO_HOME_DEG = 90;
constexpr uint8_t SERVO_RELEASE_LEFT_DEG = 30;
constexpr uint8_t SERVO_RELEASE_RIGHT_DEG = 150;
constexpr uint8_t MAX_SENSOR_COUNT = 6;
constexpr uint16_t MIRROR_CAPACITY = 512;
constexpr uint16_t RESTORE_MAX_STREAM_BYTES = 60000;
// A0..A2 of U2 tied to GND (GUIDA_MONTAGGIO) -> 0x70; AD0 of U1 tied to GND -> 0x68.
constexpr uint8_t TODO_TCA9548A_ADDRESS = 0x70;
constexpr uint8_t TODO_MPU6050_ADDRESS = 0x68;
// Verified on Schematic_Kirby_2026-11-13.pdf: U1 (MOD-MPU-6050) is on TCA9548A SD6/SC6.
constexpr int8_t TODO_IMU_BUS_CHANNEL = 6;
constexpr uint8_t TODO_KIT_CAPACITY = 12;
constexpr bool TODO_DISPENSER_BOTH_SIDES = true;
constexpr bool TODO_ENCODER_PRESENT = false;
constexpr bool TODO_SENSOR_MAP_CONFIRMED = HW_MUX_SENSORS_CONFIRMED;
constexpr bool SOFTWARE_STALL_ENABLED = true;  // tracks + no M2FB: stall detected from ToF/IMU
constexpr bool HAS_REAR_TOF = false;           // no rear distance sensor on this robot

// ---- Geometry (mm). Estimates until measured: see docs/GUIDA_MONTAGGIO.md, section 8. ----
// Distance between the faces of the left and right ToF (sensors flush with the robot sides).
constexpr uint16_t SIDE_TOF_SPAN_MM = 150;
// Distance from the robot centre (rotation axis) to the face of the two front ToF.
constexpr uint16_t FRONT_TOF_OFFSET_MM = 85;
// How far the side ToF sit in front of the robot centre (negative = behind the centre).
constexpr int16_t SIDE_TOF_FORWARD_OFFSET_MM = 0;
// Front ToF reading when the robot is centred in a tile with a wall in front.
constexpr uint16_t FRONT_WALL_TARGET_MM = TILE_MM / 2 - FRONT_TOF_OFFSET_MM;
// Side ToF reading when the robot is centred between two walls.
constexpr uint16_t SIDE_WALL_TARGET_MM = (TILE_MM - SIDE_TOF_SPAN_MM) / 2;
// A wall belongs to the current tile when it is closer than half a tile beyond the target.
constexpr uint16_t FRONT_WALL_THRESHOLD_MM = FRONT_WALL_TARGET_MM + TILE_MM / 2;
constexpr uint16_t SIDE_WALL_THRESHOLD_MM = SIDE_WALL_TARGET_MM + TILE_MM / 2;
// Front-wall squaring runs only when the wall is this close (small corrections, never a re-drive).
constexpr uint16_t FRONT_ALIGN_MAX_MM = FRONT_WALL_TARGET_MM + 80;
// Reported by the sensor array when a ToF answers but sees no target.
constexpr int16_t TOF_NO_TARGET_MM = 3000;
constexpr int16_t TOF_RELIABLE_MAX_MM = 1200;

// ---- IMU mounting. Signed axis code: 1=+X 2=+Y 3=+Z, negative = opposite direction. ----
// IMU_UP_AXIS: chip axis pointing to the sky. IMU_FORWARD_AXIS: chip axis pointing to the
// robot front. Find both with the sensor_test bench firmware (GUIDA_MONTAGGIO, section 9).
constexpr int8_t IMU_UP_AXIS = 3;
constexpr int8_t IMU_FORWARD_AXIS = 1;

// ---- Motors: M1 = left track, M2 = right track. Flip a flag if a track runs backwards. ----
constexpr bool MOTOR_LEFT_INVERTED = false;
constexpr bool MOTOR_RIGHT_INVERTED = false;

// Sensor slot directions. 0..3 = front/right/rear/left (single sensor),
// 4/5 = front-left/front-right ToF pair. Floor sensors: 0 = left, 1 = right.
constexpr int8_t DIR_FRONT_LEFT = 4;
constexpr int8_t DIR_FRONT_RIGHT = 5;
constexpr int8_t FLOOR_LEFT = 0;
constexpr int8_t FLOOR_RIGHT = 1;

enum class SensorKind : uint8_t { Disabled, ToF, Floor };
struct SensorSlot { SensorKind kind; int8_t channel; int8_t direction; };
// Slot i = connector CN(i+1). Mux channels from the schematic: CN1=ch0, CN2=ch2, CN3=ch1,
// CN4=ch5, CN5=ch3, CN6=ch4. The cable plan lives in docs/GUIDA_MONTAGGIO.md, section 4.
constexpr SensorSlot TODO_SENSOR_CHANNEL_MAP[MAX_SENSOR_COUNT] = {
    {SensorKind::ToF, 0, DIR_FRONT_LEFT},    // CN1: ToF front-left
    {SensorKind::ToF, 2, DIR_FRONT_RIGHT},   // CN2: ToF front-right
    {SensorKind::ToF, 1, 1},                 // CN3: ToF right side
    {SensorKind::ToF, 5, 3},                 // CN4: ToF left side
    {SensorKind::Floor, 3, FLOOR_LEFT},      // CN5: colour sensor front-left (under)
    {SensorKind::Floor, 4, FLOOR_RIGHT},     // CN6: colour sensor front-right (under)
};

struct Calibration {
    float gyroBias = 0;
    float headingKp = 1.8f;
    float headingKi = 0.02f;
    float headingKd = 0.1f;
    float wallKp = 0.15f;
    // MC33926 FB: 525 mV/A on a 5 V / 10-bit ADC -> 0.0093 A per count.
    float currentAmpsPerAdc = 0.0093f;
    float maxCurrentAmps = 2.5f;
    float speedMmPerSecond = 0;         // measured by the calibration bench firmware ('v')
    float rampPitchDegrees = 10;
    float levelTransitionHeightMm = 150;
    float reverseSpeedMmPerSecond = 0;  // measured by the calibration bench firmware ('v')
    float turnToleranceDegrees = 3;
    float bumpAcceleration = 3;
    uint16_t floorBlackClear = 50;
    uint16_t floorSilverClear = 1500;
    uint16_t floorMinimumClear = 20;
    uint16_t obstacleStopMm = 30;
    uint16_t blackBrakeMarginMm = 15;
    uint8_t maxPwm = 110;
    uint8_t rampPwm = 95;
    uint8_t slewPwmPerTick = 3;
    uint8_t minTurnPwm = 40;            // measured by the calibration bench firmware ('t')
    uint8_t minDrivePwm = 30;
    bool motionCalibrated = false;      // true once 'v' measured both speeds and was saved
};
}
