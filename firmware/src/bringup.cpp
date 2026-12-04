#include <Arduino.h>
#include "drivers/hardware.h"

using namespace rescue;

namespace {
constexpr bool IS_ACTUATOR_STAGE = (RESCUE_BRINGUP == 2 || RESCUE_BRINGUP == 4 || RESCUE_BRINGUP == 5);
constexpr uint32_t MOTOR_PULSE_MS = 800;
constexpr int16_t MOTOR_BENCH_PWM = 25;

const char* connectorForChannel(uint8_t ch) {
    switch (ch) {
        case 0: return "CN1";
        case 1: return "CN3";
        case 2: return "CN2";
        case 3: return "CN5";
        case 4: return "CN6";
        case 5: return "CN4";
        case 6: return "U1_MPU6050";
        default: return "NC";
    }
}

const __FlashStringHelper* identifyI2cDevice(uint8_t addr) {
    if (addr == 0x29) return F("VL53L1X");
    if (addr == 0x39) return F("APDS9960");
    if (addr == 0x68 || addr == 0x69) return F("MPU6050");
    if (addr >= 0x70 && addr <= 0x77) return F("TCA9548A");
    return F("UNKNOWN");
}

void printHexAddr(uint8_t addr) {
    Serial.print(F("0x"));
    if (addr < 0x10) Serial.write('0');
    Serial.print(addr, HEX);
}

void runI2cScan(uint32_t clockHz) {
    Wire.begin();
    Wire.setClock(clockHz);
    Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);

    Serial.print(F("I2C_SCAN_START clock_hz="));
    Serial.println(clockHz);

    // 1. Scansione bus principale (prima di toccare il multiplexer)
    uint8_t detectedMux = 0;
    uint8_t mainCount = 0;
    for (uint8_t addr = 0x03; addr <= 0x77; ++addr) {
        Wire.beginTransmission(addr);
        if (Wire.endTransmission() == 0) {
            ++mainCount;
            Serial.print(F("MAIN_BUS addr="));
            printHexAddr(addr);
            Serial.print(F(" dev="));
            Serial.println(identifyI2cDevice(addr));
            if (addr >= 0x70 && addr <= 0x77 && detectedMux == 0) detectedMux = addr;
        }
        if (Wire.getWireTimeoutFlag()) {
            Wire.clearWireTimeoutFlag();
            Serial.print(F("MAIN_BUS_TIMEOUT addr="));
            printHexAddr(addr);
            Serial.println();
        }
    }
    if (mainCount == 0) Serial.println(F("MAIN_BUS_EMPTY (check RN1/RN2 pull-ups and +5V)"));

    const uint8_t muxAddr = detectedMux ? detectedMux : config::TODO_TCA9548A_ADDRESS;
    Serial.print(F("MUX_ADDR="));
    printHexAddr(muxAddr);
    Serial.println(detectedMux ? F(" (detected)") : F(" (fallback_default)"));

    // 2. Scansione dei canali 0..7 del TCA9548A
    for (uint8_t ch = 0; ch < 8; ++ch) {
        Wire.beginTransmission(muxAddr);
        Wire.write(uint8_t(1U << ch));
        if (Wire.endTransmission() != 0) {
            Serial.print(F("MUX_NACK ch="));
            Serial.println(ch);
            continue;
        }
        for (uint8_t addr = 0x03; addr <= 0x77; ++addr) {
            if (addr == muxAddr) continue;
            Wire.beginTransmission(addr);
            if (Wire.endTransmission() == 0) {
                Serial.print(F("CH="));
                Serial.print(ch);
                Serial.print(F(" CONN="));
                Serial.print(connectorForChannel(ch));
                Serial.print(F(" ADDR="));
                printHexAddr(addr);
                Serial.print(F(" DEV="));
                Serial.println(identifyI2cDevice(addr));
            }
            if (Wire.getWireTimeoutFlag()) Wire.clearWireTimeoutFlag();
        }
    }
    Wire.beginTransmission(muxAddr);
    Wire.write(0);
    Wire.endTransmission();
    Serial.println(F("SCAN_DONE (commands: r=rescan_100k h=rescan_400k)"));
}
}  // namespace

config::Calibration calibration;
drivers::Measurements measurements;
drivers::WireMux mux(config::TODO_TCA9548A_ADDRESS);
drivers::SensorArray sensors(mux, calibration);
drivers::MotorDriver motor(calibration);
drivers::Button button;
drivers::KitDispenser dispenser;
drivers::IdentificationLight light;
uint32_t lastReport{}, lastControl{}, motorUntil{};
bool sensorsActive{};

void setup() {
    Serial.begin(config::SERIAL_BAUD);
    Serial.print(F("BENCH_STAGE="));
    Serial.print(RESCUE_BRINGUP);
    Serial.println(F(" (wheels raised; x=stop; D2=UNTOUCHED)"));
    Serial.print(F("PINS M1_PWM=")); Serial.print(PIN_M1_PWM);
    Serial.print(F(" M1_DIR=")); Serial.print(PIN_M1_DIR);
    Serial.print(F(" M2_PWM=")); Serial.print(PIN_M2_PWM);
    Serial.print(F(" M2_DIR=")); Serial.print(PIN_M2_DIR);
    Serial.print(F(" SF=")); Serial.print(TODO_PIN_MOTOR_SF);
    Serial.print(F(" M1_FB=")); Serial.println(TODO_PIN_M1_FB);

    if (RESCUE_BRINGUP == 1) {
        runI2cScan(100000UL);
        return;
    }

    if (IS_ACTUATOR_STAGE && !config::HARDWARE_CONFIRMED) {
        Serial.println(F("TODO_HARDWARE: actuator stage blocked while HARDWARE_CONFIRMED=false"));
        return;
    }

    drivers::CalibrationStore::load(calibration);
    button.begin();
    if (RESCUE_BRINGUP == 2) {
        if (!motor.begin()) Serial.println(F("MOTOR_INIT_FAIL"));
        else Serial.println(F("MOTOR_TEST commands: 1=M1+ 2=M1- 3=M2+ 4=M2- f=both+ x=stop (timeout 800ms)"));
    }
    if (RESCUE_BRINGUP == 4 && !dispenser.begin()) Serial.println(F("TODO_PIN_SERVO unassigned (-1)"));
    if (RESCUE_BRINGUP == 5 && !light.begin()) Serial.println(F("TODO_PIN_IDENTIFICATION_LIGHT unassigned (-1)"));

    if (RESCUE_BRINGUP == 3 || RESCUE_BRINGUP == 6) {
        if (config::TODO_SENSOR_MAP_CONFIRMED) {
            sensors.begin();
            sensorsActive = true;
        } else {
            sensorsActive = sensors.beginImuProbe();
            Serial.print(F("TODO_SENSOR_MAP_CONFIRMED=false; IMU_CH6_PROBE="));
            Serial.println(sensorsActive ? F("OK") : F("FAIL"));
        }
    }
}

void loop() {
    const uint32_t now = millis();
    if (Serial.available()) {
        const char command = Serial.read();
        if (RESCUE_BRINGUP == 1) {
            if (command == 'r') runI2cScan(100000UL);
            if (command == 'h') runI2cScan(config::I2C_CLOCK_HZ);
            return;
        }
        if (command == 'x') {
            motor.stop();
            dispenser.cancel();
            light.off();
            motorUntil = 0;
            Serial.println(F("STOP_ALL"));
        }
        if (RESCUE_BRINGUP == 2 && config::HARDWARE_CONFIRMED && motor.enabled()) {
            if (command == '1') { motor.target(MOTOR_BENCH_PWM, 0); motorUntil = now + MOTOR_PULSE_MS; }
            if (command == '2') { motor.target(-MOTOR_BENCH_PWM, 0); motorUntil = now + MOTOR_PULSE_MS; }
            if (command == '3') { motor.target(0, MOTOR_BENCH_PWM); motorUntil = now + MOTOR_PULSE_MS; }
            if (command == '4') { motor.target(0, -MOTOR_BENCH_PWM); motorUntil = now + MOTOR_PULSE_MS; }
            if (command == 'f') { motor.target(MOTOR_BENCH_PWM, MOTOR_BENCH_PWM); motorUntil = now + MOTOR_PULSE_MS; }
        }
        if (RESCUE_BRINGUP == 4 && config::HARDWARE_CONFIRMED && command == 's') dispenser.start(1, 0, now);
        if (RESCUE_BRINGUP == 5 && config::HARDWARE_CONFIRMED) {
            if (command == 'l') light.start(2, now);
            if (command == 'c') light.start(1, now);
        }
        if (RESCUE_BRINGUP == 6) {
            if (command == 'g') sensors.calibrateGyro();
            if (command == 'b') calibration.floorBlackClear = sensors.floorSample().clear + 10;
            if (command == 's') calibration.floorSilverClear = sensors.floorSample().clear;
            if (command == 'w') { drivers::CalibrationStore::save(calibration); Serial.println(F("CALIBRATION_SAVED")); }
        }
    }

    if (RESCUE_BRINGUP == 1) return;
    if (IS_ACTUATOR_STAGE && !config::HARDWARE_CONFIRMED) return;

    if (sensorsActive) sensors.tick(now, measurements);
    if (button.pressed(now)) {
        if (RESCUE_BRINGUP == 2) { motor.target(MOTOR_BENCH_PWM, MOTOR_BENCH_PWM); motorUntil = now + 600; }
        if (RESCUE_BRINGUP == 4) dispenser.start(1, 0, now);
        if (RESCUE_BRINGUP == 5) light.start(2, now);
        if (RESCUE_BRINGUP == 6) sensors.calibrateGyro();
    }
    if (motorUntil && int32_t(now - motorUntil) >= 0) {
        motor.stop();
        motorUntil = 0;
        Serial.println(F("MOTOR_PULSE_TIMEOUT_STOP"));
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
        for (auto value : measurements.tof) { Serial.print(value); Serial.write(' '); }
        Serial.print(F("yaw=")); Serial.print(measurements.yaw);
        Serial.print(F(" pitch=")); Serial.print(measurements.pitch);
        Serial.print(F(" floor=")); Serial.print(uint8_t(measurements.floor));
        Serial.print(F(" clear=")); Serial.print(sensors.floorSample().clear);
        Serial.print(F(" imu=")); Serial.print(measurements.imuValid ? 1 : 0);
        Serial.print(F(" amps=")); Serial.print(measurements.current);
        Serial.print(F(" fault=")); Serial.println(measurements.fault ? 1 : 0);
    }
}
