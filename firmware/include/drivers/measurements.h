// @file measurements.h
// @brief Shared sensor snapshot populated by SensorArray and MotorDriver.
#pragma once

#include <stdint.h>
#include "drivers/floor_classifier.h"

namespace rescue::drivers {

struct Measurements {
    // Fused distances per side: 0 front (average of the front pair), 1 right, 2 rear, 3 left.
    // -1 = no fresh reading, config::TOF_NO_TARGET_MM = sensor alive but nothing in range.
    int16_t tof[4]{-1, -1, -1, -1};
    // Raw front pair: [0] front-left, [1] front-right.
    int16_t tofFront[2]{-1, -1};
    float yaw{};      // degrees, clockwise positive
    float yawRate{};  // degrees/s, clockwise positive, bias removed
    float pitch{};    // degrees, nose up positive
    float roll{};     // degrees, left side up positive
    float accelerationZ{};  // body "up" acceleration minus gravity (bumps)
    float upGravity{9.8f};  // low-pass body "up" acceleration, < 0.5 g means wrong IMU axes
    float current{};
    Floor floor{Floor::Unknown};
    uint32_t floorAt{};
    uint32_t imuAt{};
    uint32_t tofAt[4]{};
    uint32_t tofFrontAt[2]{};
    bool imuValid{};
    bool floorValid{};
    bool fault{};
};

}  // namespace rescue::drivers
