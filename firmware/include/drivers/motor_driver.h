// @file motor_driver.h
// @brief Dual MC33926 motor driver wrapper: D2 enable, slew limiting, SF and current cutoff.
#pragma once

#include <Arduino.h>
#include "config.h"
#include "drivers/measurements.h"

namespace rescue::drivers {

// M1 = left track, M2 = right track (docs/GUIDA_MONTAGGIO.md). target(left, right) takes
// signed PWM, positive = forward; MOTOR_*_INVERTED fixes a track wired the other way round.
class MotorDriver {
public:
    explicit MotorDriver(config::Calibration& c) : c_(c) {}
    bool begin();
    void target(int16_t left, int16_t right);
    void stop();
    // Opens the MC33926 outputs through D2 (fault, link loss). begin()/enable() re-arm it.
    void disable();
    void enable();
    void tick(Measurements& m);
    bool enabled() const { return enabled_; }
    bool stopped() const { return left_ == 0 && right_ == 0; }
    int16_t averagePwm() const { return int16_t((abs(left_) + abs(right_)) / 2); }
    // Which protection tripped in the last tick (diagnostics: telemetry and LOG).
    bool driverFault() const { return driverFault_; }
    bool overCurrent() const { return overCurrent_; }

private:
    static bool valid(int16_t pin) { return pin >= 0 && pin < NUM_DIGITAL_PINS; }
    int16_t approach(int16_t value, int16_t target) const;
    void apply();

    config::Calibration& c_;
    int16_t targetLeft_{};
    int16_t targetRight_{};
    int16_t left_{};
    int16_t right_{};
    uint32_t overCurrentSince_{};
    bool enabled_{};
    bool driverFault_{};
    bool overCurrent_{};
};

}  // namespace rescue::drivers
