// @file drive_mix.h
// @brief Pure helpers turning heading/distance errors into left/right track commands.
//
// Sign convention: a POSITIVE heading error means the robot must rotate CLOCKWISE
// (to its right): the left track speeds up and the right track slows down.
#pragma once

#include <stdint.h>

namespace rescue::control {

struct WheelCommand {
    int16_t left;
    int16_t right;
};

inline int16_t withDeadband(float value, int16_t minimum) {
    if (value > 0 && value < minimum) return minimum;
    if (value < 0 && value > -minimum) return int16_t(-minimum);
    return int16_t(value);
}

// Spin in place; positive output turns clockwise.
inline WheelCommand spin(int16_t output) { return {output, int16_t(-output)}; }

// Drive forward at pwm with a steering correction (positive = steer clockwise).
inline WheelCommand drive(int16_t pwm, float correction) {
    return {int16_t(pwm + correction), int16_t(pwm - correction)};
}

// Corridor centring: farther from the left wall than the right one means the robot sits
// right of centre and must steer counter-clockwise (negative correction).
inline float centeringCorrection(int16_t leftMm, int16_t rightMm, float kp) {
    return kp * float(rightMm - leftMm);
}

// Squares the robot to the wall in front using the two front ToF and centres it at targetMm.
// done is set when both errors are inside the tolerance (no motion requested then).
inline WheelCommand frontAlign(int16_t frontLeftMm, int16_t frontRightMm, int16_t targetMm,
                               int16_t minPwm, int16_t maxPwm, bool& done) {
    const float angleError = float(frontLeftMm - frontRightMm);  // >0: nose points right
    const float distanceError = float(frontLeftMm + frontRightMm) / 2 - targetMm;
    const bool angleOk = angleError <= 6 && angleError >= -6;
    const bool distanceOk = distanceError <= 8 && distanceError >= -8;
    done = angleOk && distanceOk;
    if (done) {
        return {0, 0};
    }
    float rotate = angleOk ? 0 : -1.5f * angleError;  // counter-clockwise when nose points right
    float advance = distanceOk ? 0 : 1.2f * distanceError;
    const float limitPwm = float(maxPwm) / 2;
    rotate = rotate > limitPwm ? limitPwm : (rotate < -limitPwm ? -limitPwm : rotate);
    advance = advance > limitPwm ? limitPwm : (advance < -limitPwm ? -limitPwm : advance);
    if (!angleOk && distanceOk) {
        return spin(withDeadband(rotate, minPwm));
    }
    if (angleOk) {
        const int16_t pwm = withDeadband(advance, minPwm);
        return {pwm, pwm};
    }
    return {withDeadband(advance + rotate, minPwm), withDeadband(advance - rotate, minPwm)};
}

inline float nearestRightAngle(float degrees) {
    const float quarter = degrees >= 0 ? (degrees + 45.0f) : (degrees - 45.0f);
    return float(int16_t(quarter / 90.0f)) * 90.0f;
}

}  // namespace rescue::control
