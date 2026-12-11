// @file motor_driver.h
// @brief Dual MC33926 motor driver wrapper with slew limiting, SF, and current cutoff.
#pragma once

#include <Arduino.h>
#include "config.h"
#include "drivers/measurements.h"

namespace rescue::drivers {

class MotorDriver {
public:
    explicit MotorDriver(config::Calibration& c) : c_(c) {}
    bool begin();
    void target(int16_t left, int16_t right);
    void stop();
    void tick(Measurements& m);
    bool enabled() const { return enabled_; }
    bool stopped() const { return left_ == 0 && right_ == 0; }

private:
    static bool valid(int16_t pin) { return pin >= 0 && pin < NUM_DIGITAL_PINS; }
    int16_t approach(int16_t value, int16_t target) const;
    void apply();

    config::Calibration& c_;
    int16_t targetLeft_{};
    int16_t targetRight_{};
    int16_t left_{};
    int16_t right_{};
    bool enabled_{};
};

}  // namespace rescue::drivers
