#pragma once

#include <stdint.h>

namespace rescue {
constexpr int16_t UNASSIGNED_PIN = -1;
constexpr int16_t PIN_M1_DIR = 10;
constexpr int16_t PIN_M1_PWM = 12;
constexpr int16_t PIN_M2_DIR = 8;
constexpr int16_t PIN_M2_PWM = 9;
constexpr int16_t TODO_PIN_ENCODER_LEFT_A = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_ENCODER_LEFT_B = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_ENCODER_RIGHT_A = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_ENCODER_RIGHT_B = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_IDENTIFICATION_LIGHT = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_IMU_INT = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_M1_FB = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_MOTOR_SF = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_POWER_CUT_SENSE = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_SERVO = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_START_BUTTON = UNASSIGNED_PIN;
constexpr int16_t TODO_PIN_TCA9548A_RST = UNASSIGNED_PIN;
constexpr uint8_t I2C_SDA_PIN = 20;
constexpr uint8_t I2C_SCL_PIN = 21;
}
