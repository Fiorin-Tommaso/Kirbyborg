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
    // Bench helper: start only the IMU (no ToF/colour init), used by sensor_test/calibration.
    bool beginImuProbe();
    void tick(uint32_t now, Measurements& m);
    void calibrateGyro();
    bool calibrating() const { return calibrating_; }
    // Raw sample of one floor sensor (FLOOR_LEFT / FLOOR_RIGHT).
    FloorSample floorSample(uint8_t index = config::FLOOR_LEFT) const {
        return lastFloor_[index < 2 ? index : 0];
    }
    bool floorSensorValid(uint8_t index, uint32_t now) const;
    // Raw accelerometer of the last IMU read in m/s^2 (chip axes), for the bench helper.
    void rawAccel(float& x, float& y, float& z) const { x = accel_[0]; y = accel_[1]; z = accel_[2]; }
    bool imuReady() const { return imuReady_; }
    uint8_t availableMask() const;
    // Bit i set = slot i of TODO_SENSOR_CHANNEL_MAP answered within SENSOR_STALE_MS.
    uint8_t freshMask(uint32_t now) const;
    // How many times the I2C bus was unstuck since boot (diagnostics).
    uint16_t i2cRecoveries() const { return recoveries_; }

private:
    void recoverI2cBus();
    void readImu(uint32_t now, Measurements& m);
    void readSlot(uint8_t i, uint32_t now, Measurements& m, bool& readSomething);
    void storeTof(int8_t direction, int16_t value, uint32_t now, Measurements& m);
    void invalidateStale(uint32_t now, Measurements& m);
    void startImu();

    I2CMux& mux_;
    config::Calibration& c_;
    Adafruit_MPU6050 imu_;
    Adafruit_VL53L1X tof_[config::MAX_SENSOR_COUNT];
    Adafruit_APDS9960 floor_[config::MAX_SENSOR_COUNT];
    bool available_[config::MAX_SENSOR_COUNT]{};
    bool imuReady_{};
    bool calibrating_{};
    uint8_t next_{};
    uint8_t i2cErrors_{};
    uint16_t biasSamples_{};
    float biasSum_{};
    float accel_[3]{};
    uint32_t lastImu_{};
    uint32_t lastRecovery_{};
    uint32_t slotAt_[config::MAX_SENSOR_COUNT]{};
    uint16_t recoveries_{};
    FloorHysteresis hysteresis_[2];
    Floor floorState_[2]{Floor::Unknown, Floor::Unknown};
    uint32_t floorAt_[2]{};
    FloorSample lastFloor_[2]{};
};

}  // namespace rescue::drivers
