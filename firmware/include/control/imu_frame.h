// @file imu_frame.h
// @brief Maps raw MPU-6050 axes to the robot body frame (forward, left, up).
//
// Robot conventions used everywhere in the firmware:
//   yaw   grows CLOCKWISE seen from above (same as heading N=0 -> E=1 on the Pi),
//   pitch is positive with the NOSE UP, roll is positive with the LEFT side up.
#pragma once

#include <stdint.h>

namespace rescue::control {

// Signed axis code: 1=+X, 2=+Y, 3=+Z, -1=-X, -2=-Y, -3=-Z.
constexpr int8_t axisAbs(int8_t axis) { return axis < 0 ? int8_t(-axis) : axis; }
constexpr int8_t axisSign(int8_t axis) { return axis < 0 ? int8_t(-1) : int8_t(1); }

constexpr bool validImuFrame(int8_t up, int8_t forward) {
    return axisAbs(up) >= 1 && axisAbs(up) <= 3 && axisAbs(forward) >= 1 &&
           axisAbs(forward) <= 3 && axisAbs(up) != axisAbs(forward);
}

// left = up x forward (right-handed frame: x forward, y left, z up).
constexpr int8_t leftAxis(int8_t up, int8_t forward) {
    return int8_t(axisSign(up) * axisSign(forward) *
                  ((axisAbs(forward) == axisAbs(up) % 3 + 1) ? 1 : -1) *
                  (6 - axisAbs(up) - axisAbs(forward)));
}

inline float axisComponent(int8_t axis, float x, float y, float z) {
    const int8_t a = axisAbs(axis);
    const float value = a == 1 ? x : (a == 2 ? y : z);
    return axis < 0 ? -value : value;
}

struct BodyVector {
    float forward;
    float left;
    float up;
};

inline BodyVector toBody(int8_t up, int8_t forward, float x, float y, float z) {
    return {axisComponent(forward, x, y, z), axisComponent(leftAxis(up, forward), x, y, z),
            axisComponent(up, x, y, z)};
}

// Angular rates in deg/s from a body-frame gyro vector (right-hand rule).
inline float yawRateClockwise(const BodyVector& gyro) { return -gyro.up; }
inline float pitchRateNoseUp(const BodyVector& gyro) { return -gyro.left; }
inline float rollRateLeftUp(const BodyVector& gyro) { return gyro.forward; }

// Returns the signed axis code whose component dominates (used by the bench helper).
inline int8_t dominantAxis(float x, float y, float z) {
    const float ax = x < 0 ? -x : x, ay = y < 0 ? -y : y, az = z < 0 ? -z : z;
    if (ax >= ay && ax >= az) return x < 0 ? -1 : 1;
    if (ay >= az) return y < 0 ? -2 : 2;
    return z < 0 ? -3 : 3;
}

}  // namespace rescue::control
