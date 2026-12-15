// @file motor_driver.cpp
// @brief MotorDriver implementation for dual MC33926 PWM/DIR channels.
#include "drivers/motor_driver.h"
#include "control/pid.h"

namespace rescue::drivers {

bool MotorDriver::begin() {
    // D2 low first: the MC33926 outputs stay open until the driver is fully configured.
    if (valid(TODO_PIN_MOTOR_D2)) {
        pinMode(TODO_PIN_MOTOR_D2, OUTPUT);
        digitalWrite(TODO_PIN_MOTOR_D2, LOW);
    }
    enabled_ = config::HW_MOTORS_CONFIRMED && valid(TODO_PIN_M1_PWM) &&
               valid(TODO_PIN_M2_PWM) && valid(TODO_PIN_M1_DIR) &&
               valid(TODO_PIN_M2_DIR) && valid(TODO_PIN_MOTOR_D2);
    if (enabled_) {
        pinMode(TODO_PIN_M1_PWM, OUTPUT);
        pinMode(TODO_PIN_M2_PWM, OUTPUT);
        pinMode(TODO_PIN_M1_DIR, OUTPUT);
        pinMode(TODO_PIN_M2_DIR, OUTPUT);
        if (valid(TODO_PIN_MOTOR_SF)) {
            pinMode(TODO_PIN_MOTOR_SF, INPUT_PULLUP);
        }
        stop();
        enable();
    }
    return enabled_;
}

void MotorDriver::enable() {
    if (enabled_) {
        digitalWrite(TODO_PIN_MOTOR_D2, HIGH);
    }
}

void MotorDriver::disable() {
    stop();
    if (valid(TODO_PIN_MOTOR_D2)) {
        digitalWrite(TODO_PIN_MOTOR_D2, LOW);
    }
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
    const bool sf = enabled_ && valid(TODO_PIN_MOTOR_SF) && digitalRead(TODO_PIN_MOTOR_SF) == LOW;
    // Only M1 (left) has a current feedback pin on this board; M2 stalls are found by
    // the software stall detector and the yaw drift check in MotionController.
    m.current = valid(TODO_PIN_M1_FB) ? analogRead(TODO_PIN_M1_FB) * c_.currentAmpsPerAdc : 0;
    // A short inrush spike is normal for tracks: trip only on a sustained over-current.
    const uint32_t now = millis();
    if (m.current > c_.maxCurrentAmps) {
        if (!overCurrentSince_) overCurrentSince_ = now;
    } else {
        overCurrentSince_ = 0;
    }
    const bool overCurrent = overCurrentSince_ && now - overCurrentSince_ >= config::OVERCURRENT_MS;
    driverFault_ = sf;
    overCurrent_ = overCurrent;
    m.fault = sf || overCurrent;
    if (m.fault) {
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
    const int16_t left = config::MOTOR_LEFT_INVERTED ? int16_t(-left_) : left_;
    const int16_t right = config::MOTOR_RIGHT_INVERTED ? int16_t(-right_) : right_;
    digitalWrite(TODO_PIN_M1_DIR, left < 0 ? HIGH : LOW);
    digitalWrite(TODO_PIN_M2_DIR, right < 0 ? HIGH : LOW);
    analogWrite(TODO_PIN_M1_PWM, int(control::limit(abs(left), 0, c_.maxPwm)));
    analogWrite(TODO_PIN_M2_PWM, int(control::limit(abs(right), 0, c_.maxPwm)));
}

}  // namespace rescue::drivers
