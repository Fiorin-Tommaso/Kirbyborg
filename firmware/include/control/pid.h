// @file pid.h
// @brief Bounded PID controller and angle-wrapping helpers.
#pragma once

namespace rescue::control {

inline float normalizeAngle(float angle) {
    while (angle > 180) {
        angle -= 360;
    }
    while (angle < -180) {
        angle += 360;
    }
    return angle;
}

inline float limit(float value, float low, float high) {
    return value < low ? low : (value > high ? high : value);
}

class Pid {
public:
    Pid(float kp, float ki, float kd) : kp_(kp), ki_(ki), kd_(kd) {}

    float update(float error, float dt, float maximum) {
        integral_ = limit(integral_ + error * dt, -maximum, maximum);
        const float derivative = initialized_ && dt > 0 ? (error - previous_) / dt : 0;
        previous_ = error;
        initialized_ = true;
        return limit(kp_ * error + ki_ * integral_ + kd_ * derivative, -maximum, maximum);
    }

    void reset() {
        integral_ = 0;
        previous_ = 0;
        initialized_ = false;
    }

private:
    float kp_;
    float ki_;
    float kd_;
    float integral_{};
    float previous_{};
    bool initialized_{};
};

}  // namespace rescue::control
