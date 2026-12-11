// @file motor_driver.cpp
// @brief MotorDriver implementation for dual MC33926 PWM/DIR channels.
#include "drivers/motor_driver.h"
#include "control/pid.h"

namespace rescue::drivers {

bool MotorDriver::begin() {
    enabled_ = config::HW_MOTORS_CONFIRMED && valid(TODO_PIN_M1_PWM) &&
               valid(TODO_PIN_M2_PWM) && valid(TODO_PIN_M1_DIR) &&
               valid(TODO_PIN_M2_DIR);
    if (enabled_) {
        pinMode(TODO_PIN_M1_PWM, OUTPUT);
        pinMode(TODO_PIN_M2_PWM, OUTPUT);
        pinMode(TODO_PIN_M1_DIR, OUTPUT);
        pinMode(TODO_PIN_M2_DIR, OUTPUT);
        if (valid(TODO_PIN_MOTOR_SF)) {
            pinMode(TODO_PIN_MOTOR_SF, INPUT_PULLUP);
        }
        stop();
    }
    return enabled_;
}

void MotorDriver::target(int16_t left, int16_t right) {
    targetLeft_ = enabled_ ? left : 0;
    targetRight_ = enabled_ ? right : 0;
}

void MotorDriver::stop() {
    left_ = 0;
    right_ = 0;
    targetLeft_ = 0;
    targetRight_ = 0;
    apply();
}

void MotorDriver::tick(Measurements& m) {
    m.fault = enabled_ && valid(TODO_PIN_MOTOR_SF) &&
              digitalRead(TODO_PIN_MOTOR_SF) == LOW;
    // Note: U3 schematic exposes only M1FB; M2 stall is detected via yaw in MotionController.
    m.current = valid(TODO_PIN_M1_FB)
                    ? analogRead(TODO_PIN_M1_FB) * c_.currentAmpsPerAdc
                    : 0;
    if (m.fault || m.current > c_.maxCurrentAmps) {
        stop();
        return;
    }
    left_ = approach(left_, targetLeft_);
    right_ = approach(right_, targetRight_);
    apply();
}

int16_t MotorDriver::approach(int16_t value, int16_t target) const {
    const float delta = control::limit(
        target - value, -c_.slewPwmPerTick, c_.slewPwmPerTick);
    return value + int16_t(delta);
}

void MotorDriver::apply() {
    if (!enabled_) {
        return;
    }
    digitalWrite(TODO_PIN_M1_DIR, left_ < 0 ? HIGH : LOW);
    digitalWrite(TODO_PIN_M2_DIR, right_ < 0 ? HIGH : LOW);
    analogWrite(TODO_PIN_M1_PWM, int(control::limit(abs(left_), 0, c_.maxPwm)));
    analogWrite(TODO_PIN_M2_PWM, int(control::limit(abs(right_), 0, c_.maxPwm)));
}

}  // namespace rescue::drivers
