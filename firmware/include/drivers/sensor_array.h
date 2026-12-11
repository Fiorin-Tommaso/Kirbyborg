// @file sensor_array.h
// @brief Multiplexed VL53L1X, APDS9960, and MPU-6050 polling driver.
#pragma once

#include <Adafruit_APDS9960.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_VL53L1X.h>
#include "config.h"
#include "drivers/floor_classifier.h"
#include "drivers/i2c_mux.h"
#include "drivers/measurements.h"

namespace rescue::drivers {

class SensorArray {
public:
    SensorArray(I2CMux& mux, config::Calibration& c) : mux_(mux), c_(c) {}
    void begin();
    void tick(uint32_t now, Measurements& m);
    void calibrateGyro();
    bool calibrating() const { return calibrating_; }
    FloorSample floorSample() const { return lastFloor_; }

private:
    I2CMux& mux_;
    config::Calibration& c_;
    Adafruit_MPU6050 imu_;
    Adafruit_VL53L1X tof_[config::MAX_SENSOR_COUNT];
    Adafruit_APDS9960 floor_[config::MAX_SENSOR_COUNT];
    bool available_[config::MAX_SENSOR_COUNT]{};
    bool imuReady_{};
    bool calibrating_{};
    uint8_t next_{};
    uint16_t biasSamples_{};
    float biasSum_{};
    uint32_t lastImu_{};
    FloorHysteresis hysteresis_;
    FloorSample lastFloor_{};
};

}  // namespace rescue::drivers
