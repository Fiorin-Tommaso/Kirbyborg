#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <EEPROM.h>
#include <Servo.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_VL53L1X.h>
#include <Adafruit_APDS9960.h>
#include <TCA9548.h>
#include "config.h"
#include "floor_classifier.h"
#include "control/pid.h"
#include "link/crc16.h"

namespace rescue::drivers {
struct Measurements {
    int16_t tof[4]{-1, -1, -1, -1};
    float yaw{}, yawRate{}, pitch{}, roll{}, accelerationZ{}, current{};
    Floor floor{Floor::Unknown};
    uint32_t floorAt{}, imuAt{}, tofAt[4]{};
    bool imuValid{}, floorValid{}, fault{};
};

class I2CMux {
public:
    virtual bool select(int8_t channel) = 0;
    virtual void invalidate() = 0;
    virtual ~I2CMux() = default;
};
class WireMux : public I2CMux {
public:
    explicit WireMux(uint8_t address): address_(address) {}
    bool select(int8_t channel) override {
        if (channel < -1 || channel > 7) return false;
        if (channel == active_) return true;
        Wire.beginTransmission(address_);
        Wire.write(channel < 0 ? 0 : uint8_t(1 << channel));
        if (Wire.endTransmission() != 0) { active_ = -2; return false; }
        active_ = channel; return true;
    }
    void invalidate() override { active_ = -2; }
private:
    uint8_t address_; int8_t active_{-2};
};
class LibraryMux : public I2CMux {
public:
    explicit LibraryMux(uint8_t address): driver_(address) {}
    bool begin() { return driver_.begin(); }
    bool select(int8_t channel) override {
        if (channel < -1 || channel > 7) return false;
        if (channel == active_) return true;
        if (!driver_.setChannelMask(channel < 0 ? 0 : uint8_t(1 << channel))) return false;
        active_ = channel; return true;
    }
    void invalidate() override { active_ = -2; }
private:
    TCA9548 driver_; int8_t active_{-2};
};

class CalibrationStore {
public:
    static void load(config::Calibration& calibration) {
        Record record; EEPROM.get(0, record);
        if (record.magic == MAGIC && record.crc == link::crc16Ccitt(reinterpret_cast<const uint8_t*>(&record.data), sizeof(record.data))) calibration = record.data;
    }
    static void save(const config::Calibration& calibration) {
        Record record; record.magic = MAGIC; record.data = calibration;
        record.crc = link::crc16Ccitt(reinterpret_cast<const uint8_t*>(&record.data), sizeof(record.data)); EEPROM.put(0, record);
    }
private:
    static constexpr uint32_t MAGIC = 0x52434A31UL;
    struct Record { uint32_t magic; config::Calibration data; uint16_t crc; };
};

class MotorDriver {
public:
    explicit MotorDriver(config::Calibration& c): c_(c) {}
    bool begin() {
        enabled_ = config::HARDWARE_CONFIRMED && valid(PIN_M1_PWM) && valid(PIN_M2_PWM) && valid(PIN_M1_DIR) && valid(PIN_M2_DIR);
        if (enabled_) {
            pinMode(PIN_M1_PWM, OUTPUT); pinMode(PIN_M2_PWM, OUTPUT);
            pinMode(PIN_M1_DIR, OUTPUT); pinMode(PIN_M2_DIR, OUTPUT);
            if (valid(TODO_PIN_MOTOR_SF)) pinMode(TODO_PIN_MOTOR_SF, INPUT_PULLUP);
            stop();
        }
        return enabled_;
    }
    void target(int16_t left, int16_t right) { targetLeft_ = enabled_ ? left : 0; targetRight_ = enabled_ ? right : 0; }
    void stop() { left_ = right_ = targetLeft_ = targetRight_ = 0; apply(); }
    void tick(Measurements& m) {
        m.fault = enabled_ && valid(TODO_PIN_MOTOR_SF) && digitalRead(TODO_PIN_MOTOR_SF) == LOW;
        m.current = valid(TODO_PIN_M1_FB) ? analogRead(TODO_PIN_M1_FB) * c_.currentAmpsPerAdc : 0;
        if (m.fault || m.current > c_.maxCurrentAmps) { stop(); return; }
        left_ = approach(left_, targetLeft_); right_ = approach(right_, targetRight_); apply();
    }
    bool enabled() const { return enabled_; }
    bool stopped() const { return left_ == 0 && right_ == 0; }
private:
    static bool valid(int16_t pin) { return pin >= 0 && pin < NUM_DIGITAL_PINS; }
    int16_t approach(int16_t value, int16_t target) const { return value + int16_t(control::limit(target - value, -c_.slewPwmPerTick, c_.slewPwmPerTick)); }
    void apply() {
        if (!enabled_) return;
        digitalWrite(PIN_M1_DIR, left_ < 0 ? HIGH : LOW); digitalWrite(PIN_M2_DIR, right_ < 0 ? HIGH : LOW);
        analogWrite(PIN_M1_PWM, int(control::limit(abs(left_), 0, c_.maxPwm)));
        analogWrite(PIN_M2_PWM, int(control::limit(abs(right_), 0, c_.maxPwm)));
    }
    config::Calibration& c_; int16_t targetLeft_{}, targetRight_{}, left_{}, right_{}; bool enabled_{};
};

class Button {
public:
    void begin() { if (TODO_PIN_START_BUTTON >= 0) pinMode(TODO_PIN_START_BUTTON, INPUT_PULLUP); }
    bool pressed(uint32_t now) {
        if (TODO_PIN_START_BUTTON < 0) return false;
        const bool reading = digitalRead(TODO_PIN_START_BUTTON) == LOW;
        if (reading != raw_) { raw_ = reading; changed_ = now; }
        if (now - changed_ >= config::BUTTON_DEBOUNCE_MS && stable_ != raw_) { stable_ = raw_; return stable_; }
        return false;
    }
private:
    bool raw_{}, stable_{}; uint32_t changed_{};
};
class PowerSwitch {
public:
    void begin() { if (TODO_PIN_POWER_CUT_SENSE >= 0) pinMode(TODO_PIN_POWER_CUT_SENSE, INPUT_PULLUP); }
    bool cut() const { return TODO_PIN_POWER_CUT_SENSE >= 0 && digitalRead(TODO_PIN_POWER_CUT_SENSE) == LOW; }
};
class IdentificationLight {
public:
    bool begin() { if (TODO_PIN_IDENTIFICATION_LIGHT < 0) return false; pinMode(TODO_PIN_IDENTIFICATION_LIGHT, OUTPUT); off(); return true; }
    bool start(uint8_t mode, uint32_t now) { if (TODO_PIN_IDENTIFICATION_LIGHT < 0 || mode > 2) return false; mode_ = mode; since_ = now; tick(now); return true; }
    bool tick(uint32_t now) {
        if (TODO_PIN_IDENTIFICATION_LIGHT < 0) return false;
        const uint32_t elapsed = now - since_;
        if (mode_ && elapsed >= config::LIGHT_DURATION_MS) { off(); return true; }
        digitalWrite(TODO_PIN_IDENTIFICATION_LIGHT, mode_ == 1 || (mode_ == 2 && (elapsed / config::LIGHT_HALF_PERIOD_MS) % 2 == 0) ? HIGH : LOW);
        return false;
    }
    void off() { mode_ = 0; if (TODO_PIN_IDENTIFICATION_LIGHT >= 0) digitalWrite(TODO_PIN_IDENTIFICATION_LIGHT, LOW); }
    bool active() const { return mode_ != 0; }
private:
    uint8_t mode_{}; uint32_t since_{};
};
class KitDispenser {
public:
    bool begin() { if (TODO_PIN_SERVO < 0) return false; servo_.attach(TODO_PIN_SERVO); servo_.write(config::SERVO_HOME_DEG); return true; }
    bool start(uint8_t count, uint8_t side, uint32_t now) {
        if (TODO_PIN_SERVO < 0 || count == 0 || side != 0 || remaining_ != 0) return false;
        remaining_ = count; phase_ = 1; since_ = now; servo_.write(config::SERVO_RELEASE_DEG); return true;
    }
    bool tick(uint32_t now, bool& kitReleased) {
        kitReleased = false;
        if (!remaining_) return false;
        if (phase_ == 1 && now - since_ >= config::SERVO_RELEASE_MS) { servo_.write(config::SERVO_HOME_DEG); since_ = now; phase_ = 2; kitReleased = true; }
        else if (phase_ == 2 && now - since_ >= config::SERVO_HOME_MS) {
            --remaining_; if (!remaining_) { phase_ = 0; return true; }
            phase_ = 1; since_ = now; servo_.write(config::SERVO_RELEASE_DEG);
        }
        return false;
    }
    void cancel() { remaining_ = phase_ = 0; if (TODO_PIN_SERVO >= 0) servo_.write(config::SERVO_HOME_DEG); }
    bool active() const { return remaining_ != 0; }
private:
    Servo servo_; uint8_t remaining_{}, phase_{}; uint32_t since_{};
};

class SensorArray {
public:
    SensorArray(I2CMux& mux, config::Calibration& c): mux_(mux), c_(c) {}
    void begin() {
        if (!config::TODO_SENSOR_MAP_CONFIRMED) return;
        Wire.begin(); Wire.setClock(config::I2C_CLOCK_HZ); Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
        for (uint8_t i = 0; i < config::MAX_SENSOR_COUNT; ++i) {
            const auto& slot = config::TODO_SENSOR_CHANNEL_MAP[i];
            if (slot.kind == config::SensorKind::Disabled || !mux_.select(slot.channel)) continue;
            if (slot.kind == config::SensorKind::ToF) { available_[i] = tof_[i].begin(0x29, &Wire); if (available_[i]) { tof_[i].setTimingBudget(config::TOF_BUDGET_MS); available_[i] = tof_[i].startRanging(); } }
            else { available_[i] = floor_[i].begin(); if (available_[i]) floor_[i].enableColor(true); }
        }
        mux_.select(config::IMU_BUS_CHANNEL);
        imuReady_ = imu_.begin(config::TODO_MPU6050_ADDRESS, &Wire);
        if (imuReady_) { imu_.setAccelerometerRange(MPU6050_RANGE_4_G); imu_.setGyroRange(MPU6050_RANGE_500_DEG); imu_.setFilterBandwidth(MPU6050_BAND_21_HZ); }
    }
    bool beginImuProbe() {
        Wire.begin(); Wire.setClock(config::I2C_CLOCK_HZ); Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
        mux_.invalidate();
        if (!mux_.select(config::IMU_BUS_CHANNEL)) return false;
        imuReady_ = imu_.begin(config::TODO_MPU6050_ADDRESS, &Wire);
        if (imuReady_) { imu_.setAccelerometerRange(MPU6050_RANGE_4_G); imu_.setGyroRange(MPU6050_RANGE_500_DEG); imu_.setFilterBandwidth(MPU6050_BAND_21_HZ); }
        return imuReady_;
    }
    void tick(uint32_t now, Measurements& m) {
        if (Wire.getWireTimeoutFlag()) {
            recoverI2cBus();
        }
        if (imuReady_ && mux_.select(config::IMU_BUS_CHANNEL)) {
            sensors_event_t a, g, t;
            if (imu_.getEvent(&a, &g, &t)) {
                i2cErrors_ = 0;
                const float dt = lastImu_ ? (now - lastImu_) * 0.001f : 0;
                const float gyroZDeg = g.gyro.z * RAD_TO_DEG - c_.gyroBias;
                m.yawRate = gyroZDeg;
                if (dt > 0 && dt < 0.2f) {
                    m.yaw = control::normalizeAngle(m.yaw + gyroZDeg * dt);
                    const float pitch = atan2f(-a.acceleration.x, sqrtf(a.acceleration.y * a.acceleration.y + a.acceleration.z * a.acceleration.z)) * RAD_TO_DEG;
                    const float roll = atan2f(a.acceleration.y, a.acceleration.z) * RAD_TO_DEG;
                    m.pitch = 0.98f * (m.pitch + g.gyro.y * RAD_TO_DEG * dt) + 0.02f * pitch;
                    m.roll = 0.98f * (m.roll + g.gyro.x * RAD_TO_DEG * dt) + 0.02f * roll;
                }
                lastImu_ = now; m.imuAt = now; m.imuValid = true; m.accelerationZ = a.acceleration.z - 9.80665f;
                if (calibrating_) { biasSum_ += g.gyro.z * RAD_TO_DEG; if (++biasSamples_ >= config::IMU_BIAS_SAMPLES) { c_.gyroBias = biasSum_ / biasSamples_; calibrating_ = false; } }
            } else if (++i2cErrors_ >= 5 && uint32_t(now - lastRecovery_) >= 500) {
                lastRecovery_ = now;
                recoverI2cBus();
                if (mux_.select(config::IMU_BUS_CHANNEL)) imuReady_ = imu_.begin(config::TODO_MPU6050_ADDRESS, &Wire);
            }
        }
        const uint32_t pollStartUs = micros();
        uint8_t polledReady = 0;
        for (uint8_t attempt = 0; attempt < config::MAX_SENSOR_COUNT; ++attempt) {
            const uint8_t i = next_++ % config::MAX_SENSOR_COUNT;
            const auto& slot = config::TODO_SENSOR_CHANNEL_MAP[i];
            if (!available_[i] || !mux_.select(slot.channel)) continue;
            if (slot.kind == config::SensorKind::ToF && tof_[i].dataReady()) {
                const int16_t value = tof_[i].distance(); tof_[i].clearInterrupt();
                if (slot.direction >= 0 && slot.direction < 4 && value > 0) { m.tof[slot.direction] = value; m.tofAt[slot.direction] = now; }
                ++polledReady;
            } else if (slot.kind == config::SensorKind::Floor && floor_[i].colorDataReady()) {
                FloorSample sample; floor_[i].getColorData(&sample.red, &sample.green, &sample.blue, &sample.clear);
                m.floor = hysteresis_.update(classifyFloor(sample, c_)); m.floorAt = now; m.floorValid = true; lastFloor_ = sample;
                ++polledReady;
            }
            if (polledReady >= 2 || uint32_t(micros() - pollStartUs) >= 4000UL) break;
        }
        if (m.imuValid && uint32_t(now - m.imuAt) > config::SENSOR_STALE_MS) m.imuValid = false;
        if (m.floorValid && uint32_t(now - m.floorAt) > config::SENSOR_STALE_MS) { m.floorValid = false; m.floor = Floor::Unknown; }
        for (uint8_t d = 0; d < 4; ++d) {
            if (m.tof[d] > 0 && uint32_t(now - m.tofAt[d]) > config::SENSOR_STALE_MS) m.tof[d] = -1;
        }
    }
    void recoverI2cBus() {
        Wire.clearWireTimeoutFlag();
        Wire.end();
        pinMode(I2C_SDA_PIN, INPUT_PULLUP);
        pinMode(I2C_SCL_PIN, OUTPUT);
        digitalWrite(I2C_SCL_PIN, HIGH);
        for (uint8_t clk = 0; clk < 9 && digitalRead(I2C_SDA_PIN) == LOW; ++clk) {
            digitalWrite(I2C_SCL_PIN, LOW); delayMicroseconds(5);
            digitalWrite(I2C_SCL_PIN, HIGH); delayMicroseconds(5);
        }
        Wire.begin();
        Wire.setClock(config::I2C_CLOCK_HZ);
        Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
        mux_.invalidate();
    }
    void calibrateGyro() { calibrating_ = true; biasSamples_ = 0; biasSum_ = 0; }
    bool calibrating() const { return calibrating_; }
    FloorSample floorSample() const { return lastFloor_; }
private:
    I2CMux& mux_; config::Calibration& c_; Adafruit_MPU6050 imu_;
    Adafruit_VL53L1X tof_[config::MAX_SENSOR_COUNT]; Adafruit_APDS9960 floor_[config::MAX_SENSOR_COUNT];
    bool available_[config::MAX_SENSOR_COUNT]{}, imuReady_{}, calibrating_{};
    uint8_t next_{}, i2cErrors_{}; uint16_t biasSamples_{}; float biasSum_{}; uint32_t lastImu_{}, lastRecovery_{};
    FloorHysteresis hysteresis_; FloorSample lastFloor_{};
};
}
