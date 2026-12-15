// @file sensor_array.cpp
// @brief Cooperative non-blocking I2C polling for IMU, ToF pair/sides and two floor sensors.
#include "drivers/sensor_array.h"
#include "control/imu_frame.h"
#include "control/pid.h"

namespace rescue::drivers {

static_assert(control::validImuFrame(config::IMU_UP_AXIS, config::IMU_FORWARD_AXIS),
              "IMU_UP_AXIS and IMU_FORWARD_AXIS must be different axes (1..3, signed)");

namespace {
constexpr uint16_t SLOT_POLL_BUDGET_US = 4000;

void startWire() {
    Wire.begin();
    Wire.setClock(config::I2C_CLOCK_HZ);
    Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
}

void releaseMuxReset() {
    if (TODO_PIN_TCA9548A_RST >= 0) {
        pinMode(TODO_PIN_TCA9548A_RST, OUTPUT);
        digitalWrite(TODO_PIN_TCA9548A_RST, HIGH);
    }
}
}  // namespace

void SensorArray::startImu() {
    imuReady_ = imu_.begin(config::TODO_MPU6050_ADDRESS, &Wire);
    if (imuReady_) {
        imu_.setAccelerometerRange(MPU6050_RANGE_4_G);
        imu_.setGyroRange(MPU6050_RANGE_500_DEG);
        imu_.setFilterBandwidth(MPU6050_BAND_21_HZ);
    }
}

void SensorArray::begin() {
    if (!config::HW_MUX_SENSORS_CONFIRMED && !config::HW_IMU_CONFIRMED) {
        return;
    }
    releaseMuxReset();
    startWire();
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
        startImu();
    }
}

bool SensorArray::beginImuProbe() {
    releaseMuxReset();
    startWire();
    mux_.invalidate();
    if (!mux_.select(config::TODO_IMU_BUS_CHANNEL)) {
        return false;
    }
    startImu();
    return imuReady_;
}

uint8_t SensorArray::availableMask() const {
    uint8_t mask = 0;
    for (uint8_t i = 0; i < config::MAX_SENSOR_COUNT; ++i) {
        if (available_[i]) mask |= uint8_t(1U << i);
    }
    return mask;
}

uint8_t SensorArray::freshMask(uint32_t now) const {
    uint8_t mask = 0;
    for (uint8_t i = 0; i < config::MAX_SENSOR_COUNT; ++i) {
        // ToF ranges every ~50 ms and the APDS9960 integrates for ~100 ms: 300 ms of silence = lost.
        if (available_[i] && slotAt_[i] != 0 && now - slotAt_[i] <= config::SENSOR_STALE_MS) {
            mask |= uint8_t(1U << i);
        }
    }
    return mask;
}

bool SensorArray::floorSensorValid(uint8_t index, uint32_t now) const {
    return index < 2 && floorAt_[index] != 0 && now - floorAt_[index] <= config::SENSOR_STALE_MS;
}

// Denis Gaspari (feature/hardware-integration): clock out a stuck slave, then restart Wire.
// The TCA9548A reset line is pulsed too, so a mux stuck mid-transaction is released.
void SensorArray::recoverI2cBus() {
    ++recoveries_;
    Wire.clearWireTimeoutFlag();
    Wire.end();
    if (TODO_PIN_TCA9548A_RST >= 0) {
        digitalWrite(TODO_PIN_TCA9548A_RST, LOW);
        delayMicroseconds(10);
        digitalWrite(TODO_PIN_TCA9548A_RST, HIGH);
    }
    pinMode(I2C_SDA_PIN, INPUT_PULLUP);
    pinMode(I2C_SCL_PIN, OUTPUT);
    digitalWrite(I2C_SCL_PIN, HIGH);
    for (uint8_t clk = 0; clk < 9 && digitalRead(I2C_SDA_PIN) == LOW; ++clk) {
        digitalWrite(I2C_SCL_PIN, LOW);
        delayMicroseconds(5);
        digitalWrite(I2C_SCL_PIN, HIGH);
        delayMicroseconds(5);
    }
    startWire();
    mux_.invalidate();
}

void SensorArray::readImu(uint32_t now, Measurements& m) {
    sensors_event_t a, g, t;
    if (!imu_.getEvent(&a, &g, &t)) {
        if (++i2cErrors_ >= 5 && uint32_t(now - lastRecovery_) >= 500) {
            lastRecovery_ = now;
            i2cErrors_ = 0;
            recoverI2cBus();
            if (mux_.select(config::TODO_IMU_BUS_CHANNEL)) startImu();
        }
        return;
    }
    i2cErrors_ = 0;
    accel_[0] = a.acceleration.x;
    accel_[1] = a.acceleration.y;
    accel_[2] = a.acceleration.z;
    const auto acc = control::toBody(config::IMU_UP_AXIS, config::IMU_FORWARD_AXIS,
                                     a.acceleration.x, a.acceleration.y, a.acceleration.z);
    const auto gyro = control::toBody(config::IMU_UP_AXIS, config::IMU_FORWARD_AXIS,
                                      g.gyro.x * RAD_TO_DEG, g.gyro.y * RAD_TO_DEG,
                                      g.gyro.z * RAD_TO_DEG);
    const float yawRateRaw = control::yawRateClockwise(gyro);
    m.yawRate = yawRateRaw - c_.gyroBias;
    const float dt = lastImu_ ? (now - lastImu_) * 0.001f : 0;
    if (dt > 0 && dt < 0.2f) {
        m.yaw = control::normalizeAngle(m.yaw + m.yawRate * dt);
        const float pitch = atan2f(acc.forward, sqrtf(acc.left * acc.left + acc.up * acc.up)) * RAD_TO_DEG;
        const float roll = atan2f(acc.left, acc.up) * RAD_TO_DEG;
        m.pitch = 0.98f * (m.pitch + control::pitchRateNoseUp(gyro) * dt) + 0.02f * pitch;
        m.roll = 0.98f * (m.roll + control::rollRateLeftUp(gyro) * dt) + 0.02f * roll;
    }
    lastImu_ = now;
    m.imuAt = now;
    m.imuValid = true;
    m.accelerationZ = acc.up - 9.80665f;
    m.upGravity = 0.9f * m.upGravity + 0.1f * acc.up;
    if (calibrating_) {
        // Someone moved the robot during the bias window: start over instead of storing a bad bias.
        if (biasSamples_ >= 10 && fabsf(yawRateRaw - biasSum_ / biasSamples_) > 4.0f) {
            biasSamples_ = 0;
            biasSum_ = 0;
        }
        biasSum_ += yawRateRaw;
        if (++biasSamples_ >= config::IMU_BIAS_SAMPLES) {
            c_.gyroBias = biasSum_ / biasSamples_;
            calibrating_ = false;
        }
    }
}

void SensorArray::storeTof(int8_t direction, int16_t value, uint32_t now, Measurements& m) {
    if (direction == config::DIR_FRONT_LEFT || direction == config::DIR_FRONT_RIGHT) {
        const uint8_t k = direction == config::DIR_FRONT_LEFT ? 0 : 1;
        m.tofFront[k] = value;
        m.tofFrontAt[k] = now;
        const bool fresh0 = m.tofFront[0] > 0 && now - m.tofFrontAt[0] <= config::SENSOR_STALE_MS;
        const bool fresh1 = m.tofFront[1] > 0 && now - m.tofFrontAt[1] <= config::SENSOR_STALE_MS;
        if (fresh0 && fresh1) {
            const int16_t diff = m.tofFront[0] - m.tofFront[1];
            // Facing a wall the two agree: average. Very different (pillar, wall edge): nearest.
            m.tof[0] = (diff < 100 && diff > -100) ? int16_t((m.tofFront[0] + m.tofFront[1]) / 2)
                                                   : (diff < 0 ? m.tofFront[0] : m.tofFront[1]);
        } else {
            m.tof[0] = fresh0 ? m.tofFront[0] : m.tofFront[1];
        }
        m.tofAt[0] = now;
        return;
    }
    if (direction >= 0 && direction < 4) {
        m.tof[direction] = value;
        m.tofAt[direction] = now;
    }
}

void SensorArray::readSlot(uint8_t i, uint32_t now, Measurements& m, bool& readSomething) {
    const auto& slot = config::TODO_SENSOR_CHANNEL_MAP[i];
    if (!available_[i] || !mux_.select(slot.channel)) {
        return;
    }
    if (slot.kind == config::SensorKind::ToF && tof_[i].dataReady()) {
        int16_t value = tof_[i].distance();
        tof_[i].clearInterrupt();
        // The sensor answered: 0 or an absurd value means "nothing in range", not "dead".
        if (value <= 0 || value > config::TOF_NO_TARGET_MM) {
            value = config::TOF_NO_TARGET_MM;
        }
        storeTof(slot.direction, value, now, m);
        slotAt_[i] = now;
        readSomething = true;
    } else if (slot.kind == config::SensorKind::Floor && floor_[i].colorDataReady()) {
        const uint8_t k = slot.direction == config::FLOOR_RIGHT ? 1 : 0;
        FloorSample sample;
        floor_[i].getColorData(&sample.red, &sample.green, &sample.blue, &sample.clear);
        lastFloor_[k] = sample;
        floorState_[k] = hysteresis_[k].update(classifyFloor(sample, c_));
        floorAt_[k] = now;
        slotAt_[i] = now;
        readSomething = true;
    }
}

void SensorArray::invalidateStale(uint32_t now, Measurements& m) {
    if (m.imuValid && now - m.imuAt > config::SENSOR_STALE_MS) {
        m.imuValid = false;
    }
    for (uint8_t d = 0; d < 4; ++d) {
        if (m.tof[d] > 0 && now - m.tofAt[d] > config::SENSOR_STALE_MS) m.tof[d] = -1;
    }
    for (uint8_t k = 0; k < 2; ++k) {
        if (m.tofFront[k] > 0 && now - m.tofFrontAt[k] > config::SENSOR_STALE_MS) m.tofFront[k] = -1;
    }
    const bool left = floorSensorValid(0, now), right = floorSensorValid(1, now);
    const Floor fused = fuseFloor(floorState_[0], left, floorState_[1], right);
    if (left || right) {
        m.floor = fused;
        m.floorAt = now;
        m.floorValid = fused != Floor::Unknown;
    } else if (m.floorValid && now - m.floorAt > config::SENSOR_STALE_MS) {
        m.floorValid = false;
        m.floor = Floor::Unknown;
    }
}

void SensorArray::tick(uint32_t now, Measurements& m) {
    if (Wire.getWireTimeoutFlag()) {
        recoverI2cBus();
    }
    if (imuReady_ && mux_.select(config::TODO_IMU_BUS_CHANNEL)) {
        readImu(now, m);
    }
    // Read every slot that has fresh data, bounded in time so the 10 ms loop stays responsive.
    const uint32_t start = micros();
    for (uint8_t attempt = 0; attempt < config::MAX_SENSOR_COUNT; ++attempt) {
        bool readSomething = false;
        readSlot(next_++ % config::MAX_SENSOR_COUNT, now, m, readSomething);
        if (uint32_t(micros() - start) >= SLOT_POLL_BUDGET_US) {
            break;
        }
    }
    invalidateStale(now, m);
}

void SensorArray::calibrateGyro() {
    calibrating_ = true;
    biasSamples_ = 0;
    biasSum_ = 0;
}

}  // namespace rescue::drivers
