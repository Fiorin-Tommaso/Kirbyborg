// @file measurements.h
// @brief Shared sensor snapshot populated by SensorArray and MotorDriver.
#pragma once

#include <stdint.h>
#include "drivers/floor_classifier.h"

namespace rescue::drivers {

struct Measurements {
    int16_t tof[4]{-1, -1, -1, -1};
    float yaw{};
    float pitch{};
    float roll{};
    float accelerationZ{};
    float current{};
    Floor floor{Floor::Unknown};
    uint32_t floorAt{};
    uint32_t imuAt{};
    uint32_t tofAt[4]{};
    bool imuValid{};
    bool floorValid{};
    bool fault{};
};

}  // namespace rescue::drivers
