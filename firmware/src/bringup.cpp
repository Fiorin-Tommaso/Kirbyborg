// @file bringup.cpp
// @brief Bench bring-up firmware selectable via RESCUE_BRINGUP build flag.
#include <Arduino.h>
#include "drivers/hardware.h"

using namespace rescue;

namespace {

config::Calibration calibration;
drivers::Measurements measurements;
drivers::WireMux mux(config::TODO_TCA9548A_ADDRESS);
drivers::SensorArray sensors(mux, calibration);
drivers::MotorDriver motor(calibration);
drivers::Button button;
drivers::KitDispenser dispenser;
drivers::IdentificationLight light;
uint32_t lastReport = 0;
uint32_t lastControl = 0;
uint32_t motorUntil = 0;
uint8_t address = 1;
uint8_t channel = 0;
bool scanning = false;

bool benchEnabled() {
    if (RESCUE_BRINGUP == 1 || RESCUE_BRINGUP == 3 || RESCUE_BRINGUP == 6) {
        return config::HW_MUX_SENSORS_CONFIRMED || config::HW_IMU_CONFIRMED;
    }
    if (RESCUE_BRINGUP == 2) return config::HW_MOTORS_CONFIRMED;
    if (RESCUE_BRINGUP == 4) return config::HW_SERVO_CONFIRMED;
    if (RESCUE_BRINGUP == 5) return config::HW_LED_CONFIRMED;
    return false;
}

void handleSerialCommand() {
    if (!Serial.available()) {
        return;
    }
    const char command = Serial.read();
    if (command == 'x') {
        motor.stop();
        dispenser.cancel();
        light.off();
        motorUntil = 0;
    }
    if (RESCUE_BRINGUP == 6 && motor.stopped()) {
        if (command == 'g') sensors.calibrateGyro();
        if (command == 'b') calibration.floorBlackClear = sensors.floorSample().clear + 10;
        if (command == 's') calibration.floorSilverClear = sensors.floorSample().clear;
        if (command == 'w') drivers::CalibrationStore::save(calibration);
    }
    if (RESCUE_BRINGUP == 1 && command == 'r') {
        scanning = true;
        channel = 0;
        address = 1;
    }
}

void stepI2cScan(uint32_t now) {
    if (now - lastControl < 5) {
        return;
    }
    lastControl = now;
    if (!mux.select(channel)) {
        Serial.println(F("MUX NACK"));
        scanning = false;
        return;
    }
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
        Serial.print(F("channel="));
        Serial.print(channel);
        Serial.print(F(" address=0x"));
        Serial.println(address, HEX);
    }
    if (++address >= 127) {
        address = 1;
        if (++channel >= 8) {
            scanning = false;
            mux.select(-1);
            Serial.println(F("SCAN_DONE"));
        }
    }
}

}  // namespace

void setup() {
    Serial.begin(config::SERIAL_BAUD);
    Serial.println(F("BENCH ONLY: wheels raised; x stops actuators; D2 untouched"));
    if (!benchEnabled()) {
        Serial.println(F("TODO_HARDWARE: bench subsystem disabled"));
        return;
    }
    drivers::CalibrationStore::load(calibration);
    motor.begin();
    button.begin();
    dispenser.begin();
    light.begin();
    sensors.begin();
    scanning = (RESCUE_BRINGUP == 1);
}

void loop() {
    if (!benchEnabled()) {
        return;
    }
    const uint32_t now = millis();
    handleSerialCommand();
    if (RESCUE_BRINGUP == 1 && scanning) {
        stepI2cScan(now);
        return;
    }
    sensors.tick(now, measurements);
    if (button.pressed(now)) {
        if (RESCUE_BRINGUP == 2) {
            motor.target(20, 20);
            motorUntil = now + 600;
        }
        if (RESCUE_BRINGUP == 4) dispenser.start(1, 0, now);
        if (RESCUE_BRINGUP == 5) light.start(2, now);
        if (RESCUE_BRINGUP == 6) sensors.calibrateGyro();
    }
    if (motorUntil && int32_t(now - motorUntil) >= 0) {
        motor.stop();
        motorUntil = 0;
    }
    if (now - lastControl >= config::CONTROL_PERIOD_MS) {
        lastControl = now;
        motor.tick(measurements);
        bool released = false;
        dispenser.tick(now, released);
        light.tick(now);
    }
    if (now - lastReport >= 200) {
        lastReport = now;
        Serial.print(F("tof="));
        for (auto value : measurements.tof) {
            Serial.print(value);
            Serial.write(' ');
        }
        Serial.print(F("yaw="));
        Serial.print(measurements.yaw);
        Serial.print(F(" pitch="));
        Serial.print(measurements.pitch);
        Serial.print(F(" floor="));
        Serial.print(uint8_t(measurements.floor));
        Serial.print(F(" clear="));
        Serial.print(sensors.floorSample().clear);
        Serial.print(F(" amps="));
        Serial.print(measurements.current);
        Serial.print(F(" fault="));
        Serial.println(measurements.fault);
    }
}
