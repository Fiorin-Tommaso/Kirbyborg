// @file sensor_array.cpp
// @brief Cooperative non-blocking I2C polling for IMU, ToF, and floor sensors.
#include "drivers/sensor_array.h"
#include "control/pid.h"

namespace rescue::drivers {

void SensorArray::begin() {
    if (!config::HW_MUX_SENSORS_CONFIRMED && !config::HW_IMU_CONFIRMED) {
        return;
    }
    Wire.begin();
    Wire.setClock(config::I2C_CLOCK_HZ);
    Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
    if (config::HW_MUX_SENSORS_CONFIRMED) {
        for (uint8_t i = 0; i < config::MAX_SENSOR_COUNT; ++i) {
            const auto& slot = config::TODO_SENSOR_CHANNEL_MAP[i];
            if (slot.kind == config::SensorKind::Disabled || !mux_.select(slot.channel)) {
                continue;
            }
            if (slot.kind == config::SensorKind::ToF) {
                available_[i] = tof_[i].begin(0x29, &Wire);
                if (available_[i]) {
                    tof_[i].setTimingBudget(config::TOF_BUDGET_MS);
                    available_[i] = tof_[i].startRanging();
                }
            } else {
                available_[i] = floor_[i].begin();
                if (available_[i]) {
                    floor_[i].enableColor(true);
                }
            }
        }
    }
    if (config::HW_IMU_CONFIRMED && mux_.select(config::TODO_IMU_BUS_CHANNEL)) {
        imuReady_ = imu_.begin(config::TODO_MPU6050_ADDRESS, &Wire);
        if (imuReady_) {
            imu_.setAccelerometerRange(MPU6050_RANGE_4_G);
            imu_.setGyroRange(MPU6050_RANGE_500_DEG);
            imu_.setFilterBandwidth(MPU6050_BAND_21_HZ);
        }
    }
}

void SensorArray::tick(uint32_t now, Measurements& m) {
    // Recover from a locked I2C transaction before attempting mux selection.
    if (Wire.getWireTimeoutFlag()) {
        Wire.clearWireTimeoutFlag();
        Wire.end();
        Wire.begin();
        Wire.setClock(config::I2C_CLOCK_HZ);
        Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
        mux_.invalidate();
    }
    if (imuReady_ && mux_.select(config::TODO_IMU_BUS_CHANNEL)) {
        sensors_event_t a, g, t;
        if (imu_.getEvent(&a, &g, &t)) {
            const float dt = lastImu_ ? (now - lastImu_) * 0.001f : 0;
            if (dt > 0 && dt < 0.2f) {
                m.yaw = control::normalizeAngle(
                    m.yaw + (g.gyro.z * RAD_TO_DEG - c_.gyroBias) * dt);
                const float accelMag = sqrtf(
                    a.acceleration.y * a.acceleration.y +
                    a.acceleration.z * a.acceleration.z);
                const float pitch = atan2f(-a.acceleration.x, accelMag) * RAD_TO_DEG;
                const float roll = atan2f(a.acceleration.y, a.acceleration.z) * RAD_TO_DEG;
                m.pitch = 0.98f * (m.pitch + g.gyro.y * RAD_TO_DEG * dt) + 0.02f * pitch;
                m.roll = 0.98f * (m.roll + g.gyro.x * RAD_TO_DEG * dt) + 0.02f * roll;
            }
            lastImu_ = now;
            m.imuAt = now;
            m.imuValid = true;
            m.accelerationZ = a.acceleration.z - 9.80665f;
            if (calibrating_) {
                biasSum_ += g.gyro.z * RAD_TO_DEG;
                if (++biasSamples_ >= config::IMU_BIAS_SAMPLES) {
                    c_.gyroBias = biasSum_ / biasSamples_;
                    calibrating_ = false;
                }
            }
        }
    }
    // Poll one ready slot per tick so the 10 ms control loop stays bounded.
    for (uint8_t attempt = 0; attempt < config::MAX_SENSOR_COUNT; ++attempt) {
        const uint8_t i = next_++ % config::MAX_SENSOR_COUNT;
        const auto& slot = config::TODO_SENSOR_CHANNEL_MAP[i];
        if (!available_[i] || !mux_.select(slot.channel)) {
            continue;
        }
        if (slot.kind == config::SensorKind::ToF && tof_[i].dataReady()) {
            const int16_t value = tof_[i].distance();
            tof_[i].clearInterrupt();
            if (slot.direction >= 0 && slot.direction < 4 && value > 0) {
                m.tof[slot.direction] = value;
                m.tofAt[slot.direction] = now;
            }
        } else if (slot.kind == config::SensorKind::Floor && floor_[i].colorDataReady()) {
            FloorSample sample;
            floor_[i].getColorData(&sample.red, &sample.green, &sample.blue, &sample.clear);
            m.floor = hysteresis_.update(classifyFloor(sample, c_));
            m.floorAt = now;
            m.floorValid = true;
            lastFloor_ = sample;
        }
        break;
    }
}

void SensorArray::calibrateGyro() {
    calibrating_ = true;
    biasSamples_ = 0;
    biasSum_ = 0;
}

}  // namespace rescue::drivers
