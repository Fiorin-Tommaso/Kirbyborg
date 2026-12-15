// @file bringup.cpp
// @brief Bench bring-up firmware selectable via RESCUE_BRINGUP build flag.
//   1 i2c_scan    read-only scan of the main bus and of every mux channel (Denis Gaspari)
//   2 motor_test  short track pulses, wheels/tracks lifted
//   3 sensor_test live readings of the 6 mux sensors and the IMU, IMU axis helper
//   4 servo_test  dispenser left/right
//   5 led_test    identification light
//   6 calibration gyro bias, min turn PWM, speeds from the front ToF, floor thresholds
// Every command is a single character sent from the serial monitor (115200 baud).
#include <Arduino.h>
#include "control/drive_mix.h"
#include "control/imu_frame.h"
#include "drivers/hardware.h"

using namespace rescue;

namespace {
constexpr bool IS_ACTUATOR_STAGE = (RESCUE_BRINGUP == 2 || RESCUE_BRINGUP == 4 || RESCUE_BRINGUP == 5);
constexpr uint32_t MOTOR_PULSE_MS = 800;
constexpr int16_t MOTOR_BENCH_PWM = 60;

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
uint32_t lastSensor = 0;
uint32_t motorUntil = 0;
bool sensorsActive = false;
int8_t detectedUp = 0;

// Connector name (as printed on the PCB) and the sensor the assembly guide puts there.
const char* connectorForChannel(uint8_t ch) {
    static const char* const names[] = {"CN1", "CN3", "CN2", "CN5", "CN6", "CN4", "U1_MPU6050", "NC"};
    return ch < 8 ? names[ch] : "NC";
}

const char* roleForChannel(uint8_t ch) {
    static const char* const roles[] = {"ToF_avanti_sx", "ToF_destro", "ToF_avanti_dx", "colore_sx",
                                        "colore_dx", "ToF_sinistro", "IMU", "libero"};
    return ch < 8 ? roles[ch] : "libero";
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

// Read-only scan (no actuator touched): first the main bus to find the mux address,
// then every mux channel. Output format parsed by tools/i2c_scan/run.py --analyze-log.
void runI2cScan(uint32_t clockHz) {
    if (TODO_PIN_TCA9548A_RST >= 0) {
        pinMode(TODO_PIN_TCA9548A_RST, OUTPUT);
        digitalWrite(TODO_PIN_TCA9548A_RST, HIGH);
    }
    Wire.begin();
    Wire.setClock(clockHz);
    Wire.setWireTimeout(config::I2C_TIMEOUT_US, true);
    Serial.print(F("I2C_SCAN_START clock_hz="));
    Serial.println(clockHz);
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
    if (mainCount == 0) Serial.println(F("MAIN_BUS_EMPTY (check +5V, RN1/RN2 pull-ups, U2)"));
    const uint8_t muxAddr = detectedMux ? detectedMux : config::TODO_TCA9548A_ADDRESS;
    Serial.print(F("MUX_ADDR="));
    printHexAddr(muxAddr);
    Serial.println(detectedMux ? F(" (detected)") : F(" (fallback_default)"));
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
                Serial.print(identifyI2cDevice(addr));
                Serial.print(F(" ROLE="));
                Serial.println(roleForChannel(ch));
            }
            if (Wire.getWireTimeoutFlag()) Wire.clearWireTimeoutFlag();
        }
    }
    Wire.beginTransmission(muxAddr);
    Wire.write(0);
    Wire.endTransmission();
    Serial.println(F("SCAN_DONE (commands: r=rescan_100k h=rescan_400k)"));
}

bool aborted = false;

// Runs sensors and motor control for ms milliseconds (blocking, bench only).
// Sending 'x' aborts the running calibration and stops the tracks.
void serviceFor(uint32_t ms) {
    if (aborted) {
        motor.stop();
        return;
    }
    const uint32_t start = millis();
    while (millis() - start < ms) {
        const uint32_t now = millis();
        if (sensorsActive && now - lastSensor >= config::SENSOR_PERIOD_MS) {
            lastSensor = now;
            sensors.tick(now, measurements);
        }
        if (now - lastControl >= config::CONTROL_PERIOD_MS) {
            lastControl = now;
            motor.tick(measurements);
        }
        if (Serial.available() && Serial.peek() == 'x') {
            aborted = true;
            motor.stop();
            return;
        }
    }
}

int16_t frontNow() {
    return measurements.tof[0] > 0 && millis() - measurements.tofAt[0] <= config::SENSOR_STALE_MS
               ? measurements.tof[0]
               : -1;
}

void printCalibration() {
    Serial.print(F("CAL gyroBias="));
    Serial.print(calibration.gyroBias);
    Serial.print(F(" speed="));
    Serial.print(calibration.speedMmPerSecond);
    Serial.print(F(" reverse="));
    Serial.print(calibration.reverseSpeedMmPerSecond);
    Serial.print(F(" minTurnPwm="));
    Serial.print(calibration.minTurnPwm);
    Serial.print(F(" minDrivePwm="));
    Serial.print(calibration.minDrivePwm);
    Serial.print(F(" black<"));
    Serial.print(calibration.floorBlackClear);
    Serial.print(F(" dead<"));
    Serial.print(calibration.floorMinimumClear);
    Serial.print(F(" silver>="));
    Serial.print(calibration.floorSilverClear);
    Serial.print(F(" motionCalibrated="));
    Serial.println(calibration.motionCalibrated ? 1 : 0);
}

// 'g': gyro bias with the robot standing still.
void calibrateGyroBlocking() {
    Serial.println(F("GYRO: robot fermo, 3 secondi..."));
    sensors.calibrateGyro();
    const uint32_t start = millis();
    while (sensors.calibrating() && millis() - start < 8000 && !aborted) serviceFor(50);
    Serial.print(F("GYRO_BIAS="));
    Serial.println(calibration.gyroBias);
}

// 't': smallest PWM that really rotates the robot; also checks the turn sign convention.
void calibrateMinTurn() {
    Serial.println(F("MIN_TURN: robot a terra, spazio libero intorno"));
    const uint8_t savedMax = calibration.maxPwm;
    calibration.maxPwm = 220;
    bool found = false;
    for (int16_t pwm = 20; pwm <= 220 && !found && !aborted; pwm += 5) {
        const control::WheelCommand cmd = control::spin(pwm);  // clockwise
        motor.target(cmd.left, cmd.right);
        serviceFor(500);
        float rate = 0;
        for (uint8_t i = 0; i < 10; ++i) {
            serviceFor(20);
            rate += measurements.yawRate / 10;
        }
        if (fabsf(rate) > 30) {
            found = true;
            calibration.minTurnPwm = uint8_t(pwm + 5);
            calibration.minDrivePwm = uint8_t((pwm * 3) / 4 > 20 ? (pwm * 3) / 4 : 20);
            Serial.print(F("MIN_TURN_PWM="));
            Serial.println(calibration.minTurnPwm);
            if (rate < 0) {
                Serial.println(F("ERRORE_SEGNO: comando orario ma yaw diminuisce."));
                Serial.println(F("Controlla IMU_UP_AXIS (sensor_test 'a') e MOTOR_*_INVERTED."));
            } else {
                Serial.println(F("SEGNO_OK: rotazione oraria = yaw positivo"));
            }
        }
    }
    motor.stop();
    calibration.maxPwm = savedMax;
    if (!found) Serial.println(F("MIN_TURN_FAIL: il robot non gira nemmeno a 220, controlla motori/D2"));
    if (found && calibration.minTurnPwm > calibration.maxPwm) {
        Serial.println(F("ATTENZIONE: minTurnPwm > maxPwm, aumenta maxPwm in config.h"));
    }
}

float measureSpeed(int16_t pwm, uint32_t accelerateMs, uint32_t measureMs) {
    motor.target(pwm, pwm);
    serviceFor(accelerateMs);
    const int16_t d0 = frontNow();
    const uint32_t t0 = millis();
    const uint32_t start = millis();
    while (millis() - start < measureMs && !aborted) {
        serviceFor(20);
        if (pwm > 0 && frontNow() > 0 && frontNow() < 250) break;
    }
    const int16_t d1 = frontNow();
    const uint32_t t1 = millis();
    motor.stop();
    serviceFor(800);
    if (aborted || d0 <= 0 || d1 <= 0 || t1 <= t0) return 0;
    const float travelled = pwm > 0 ? float(d0 - d1) : float(d1 - d0);
    return travelled * 1000.0f / float(t1 - t0);
}

// 'v': speeds measured with the front ToF while driving towards / away from a wall.
void calibrateSpeeds() {
    serviceFor(300);
    const int16_t front = frontNow();
    if (front < 600 || front > 1100) {
        Serial.println(F("SPEED: metti il robot dritto davanti a un muro a 60-110 cm"));
        return;
    }
    const float forward = measureSpeed(calibration.maxPwm, 400, 1500);
    const float reverse = measureSpeed(int16_t(-calibration.rampPwm), 400, 1000);
    Serial.print(F("SPEED_FORWARD="));
    Serial.print(forward);
    Serial.print(F(" mm/s  SPEED_REVERSE="));
    Serial.print(reverse);
    Serial.println(F(" mm/s"));
    if (forward > 20 && reverse > 20) {
        calibration.speedMmPerSecond = forward;
        calibration.reverseSpeedMmPerSecond = reverse;
        calibration.motionCalibrated = true;
        Serial.println(F("SPEED_OK: premi 'w' per salvare"));
    } else {
        Serial.println(F("SPEED_FAIL: misura non valida, ripeti"));
    }
}

void printImuAxes(bool noseUp) {
    float x, y, z;
    sensors.rawAccel(x, y, z);
    Serial.print(F("ACC x="));
    Serial.print(x);
    Serial.print(F(" y="));
    Serial.print(y);
    Serial.print(F(" z="));
    Serial.println(z);
    if (!noseUp) {
        detectedUp = control::dominantAxis(x, y, z);
        Serial.print(F("IMU_UP_AXIS = "));
        Serial.println(detectedUp);
        Serial.println(F("Ora alza il MUSO del robot di ~30 gradi e premi 'n'"));
        return;
    }
    if (detectedUp == 0) {
        Serial.println(F("Prima premi 'a' con il robot appoggiato in piano"));
        return;
    }
    const int8_t a = control::axisAbs(detectedUp);
    const float fx = a == 1 ? 0 : x, fy = a == 2 ? 0 : y, fz = a == 3 ? 0 : z;
    Serial.print(F("IMU_FORWARD_AXIS = "));
    Serial.println(control::dominantAxis(fx, fy, fz));
    Serial.println(F("Copia i due valori in firmware/include/config.h"));
}

void printSensors() {
    const uint32_t now = millis();
    Serial.print(F("ToF avanti sx="));
    Serial.print(measurements.tofFront[0]);
    Serial.print(F(" avanti dx="));
    Serial.print(measurements.tofFront[1]);
    Serial.print(F(" destro="));
    Serial.print(measurements.tof[1]);
    Serial.print(F(" sinistro="));
    Serial.print(measurements.tof[3]);
    Serial.print(F(" | colore sx="));
    Serial.print(sensors.floorSample(config::FLOOR_LEFT).clear);
    Serial.print(sensors.floorSensorValid(config::FLOOR_LEFT, now) ? F("") : F("(!)"));
    Serial.print(F(" dx="));
    Serial.print(sensors.floorSample(config::FLOOR_RIGHT).clear);
    Serial.print(sensors.floorSensorValid(config::FLOOR_RIGHT, now) ? F("") : F("(!)"));
    Serial.print(F(" floor="));
    Serial.print(uint8_t(measurements.floor));
    Serial.print(F(" | yaw="));
    Serial.print(measurements.yaw);
    Serial.print(F(" pitch="));
    Serial.print(measurements.pitch);
    Serial.print(F(" roll="));
    Serial.print(measurements.roll);
    Serial.print(F(" up_g="));
    Serial.print(measurements.upGravity);
    Serial.print(F(" sensori=0b"));
    Serial.print(sensors.availableMask(), BIN);
    Serial.print(F(" amps="));
    Serial.print(measurements.current);
    Serial.print(F(" fault="));
    Serial.println(measurements.fault ? 1 : 0);
}

void pulse(int16_t left, int16_t right, uint32_t now) {
    motor.target(left, right);
    motorUntil = now + MOTOR_PULSE_MS;
}

void handleCommand(char command, uint32_t now) {
    if (RESCUE_BRINGUP == 1) {
        if (command == 'r') runI2cScan(100000UL);
        if (command == 'h') runI2cScan(400000UL);
        return;
    }
    if (command == 'x') {
        motor.stop();
        dispenser.cancel();
        light.off();
        motorUntil = 0;
        Serial.println(F("STOP_ALL"));
    }
    if (RESCUE_BRINGUP == 2 && motor.enabled()) {
        if (command == '1') pulse(MOTOR_BENCH_PWM, 0, now);    // left track forward
        if (command == '2') pulse(-MOTOR_BENCH_PWM, 0, now);   // left track backward
        if (command == '3') pulse(0, MOTOR_BENCH_PWM, now);    // right track forward
        if (command == '4') pulse(0, -MOTOR_BENCH_PWM, now);   // right track backward
        if (command == 'f') pulse(MOTOR_BENCH_PWM, MOTOR_BENCH_PWM, now);
        if (command == 'b') pulse(-MOTOR_BENCH_PWM, -MOTOR_BENCH_PWM, now);
    }
    if (RESCUE_BRINGUP == 3) {
        if (command == 'a') printImuAxes(false);
        if (command == 'n') printImuAxes(true);
    }
    if (RESCUE_BRINGUP == 4) {
        if (command == 'l') dispenser.start(1, 0, now);
        if (command == 'r') dispenser.start(1, 1, now);
    }
    if (RESCUE_BRINGUP == 5) {
        if (command == 'l') light.start(2, now);
        if (command == 'c') light.start(1, now);
    }
    if (RESCUE_BRINGUP == 6) {
        if (command == 'g') calibrateGyroBlocking();
        if (command == 't') calibrateMinTurn();
        if (command == 'v') calibrateSpeeds();
        if (command == 'b') {
            drivers::calibrateBlackFloor(calibration, sensors.floorSample(config::FLOOR_LEFT).clear,
                                         sensors.floorSample(config::FLOOR_RIGHT).clear);
        }
        if (command == 's') {
            drivers::calibrateSilverFloor(calibration, sensors.floorSample(config::FLOOR_LEFT).clear,
                                          sensors.floorSample(config::FLOOR_RIGHT).clear);
        }
        if (command == 'w') {
            drivers::CalibrationStore::save(calibration);
            Serial.println(F("CALIBRATION_SAVED"));
        }
        printCalibration();
    }
}

bool stageEnabled() {
    if (RESCUE_BRINGUP == 2) return config::HW_MOTORS_CONFIRMED;
    if (RESCUE_BRINGUP == 4) return config::HW_SERVO_CONFIRMED;
    if (RESCUE_BRINGUP == 5) return config::HW_LED_CONFIRMED;
    return true;
}

}  // namespace

void setup() {
    Serial.begin(config::SERIAL_BAUD);
    Serial.print(F("BENCH_STAGE="));
    Serial.print(RESCUE_BRINGUP);
    Serial.println(F(" (cingoli sollevati per motor_test; x = stop)"));
    if (RESCUE_BRINGUP == 1) {
        runI2cScan(100000UL);
        return;
    }
    if (IS_ACTUATOR_STAGE && !stageEnabled()) {
        Serial.println(F("STAGE_DISABLED: flag HW_* a false in config.h"));
        return;
    }
    drivers::CalibrationStore::load(calibration);
    button.begin();
    if (RESCUE_BRINGUP == 2 || RESCUE_BRINGUP == 6) {
        if (!motor.begin()) Serial.println(F("MOTOR_INIT_FAIL"));
    }
    if (RESCUE_BRINGUP == 2) {
        Serial.println(F("1=sx avanti 2=sx indietro 3=dx avanti 4=dx indietro f=avanti b=indietro"));
    }
    if (RESCUE_BRINGUP == 4 && !dispenser.begin()) Serial.println(F("SERVO_INIT_FAIL"));
    if (RESCUE_BRINGUP == 4) Serial.println(F("l=rilascio sinistra r=rilascio destra"));
    if (RESCUE_BRINGUP == 5 && !light.begin()) Serial.println(F("LED_INIT_FAIL"));
    if (RESCUE_BRINGUP == 5) Serial.println(F("l=lampeggio 5 s c=fisso 5 s"));
    if (RESCUE_BRINGUP == 3 || RESCUE_BRINGUP == 6) {
        sensors.begin();
        sensorsActive = true;
        Serial.print(F("SENSORI_OK_MASK=0b"));
        Serial.print(sensors.availableMask(), BIN);
        Serial.println(F(" (bit0=CN1 ... bit5=CN6)"));
        Serial.print(F("IMU="));
        Serial.println(sensors.imuReady() ? F("OK") : F("FAIL"));
    }
    if (RESCUE_BRINGUP == 3) Serial.println(F("a=asse SU (robot in piano)  n=asse AVANTI (muso alzato)"));
    if (RESCUE_BRINGUP == 6) {
        Serial.println(F("g=gyro t=PWM minimo rotazione v=velocita (davanti a un muro)"));
        Serial.println(F("b=soglia nero (su tile nera) s=soglia argento w=salva in EEPROM"));
        printCalibration();
    }
}

void loop() {
    const uint32_t now = millis();
    if (Serial.available()) {
        const char command = char(Serial.read());
        if (command != '\n' && command != '\r' && command != ' ') {
            aborted = false;
            handleCommand(command, now);
        }
    }
    if (RESCUE_BRINGUP == 1 || (IS_ACTUATOR_STAGE && !stageEnabled())) {
        return;
    }
    if (sensorsActive && now - lastSensor >= config::SENSOR_PERIOD_MS) {
        lastSensor = now;
        sensors.tick(now, measurements);
    }
    if (button.pressed(now)) {
        Serial.println(F("BUTTON_PRESSED"));
        if (RESCUE_BRINGUP == 2) pulse(MOTOR_BENCH_PWM, MOTOR_BENCH_PWM, now);
        if (RESCUE_BRINGUP == 4) dispenser.start(1, 0, now);
        if (RESCUE_BRINGUP == 5) light.start(2, now);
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
    if (sensorsActive && now - lastReport >= 300) {
        lastReport = now;
        printSensors();
    }
}
