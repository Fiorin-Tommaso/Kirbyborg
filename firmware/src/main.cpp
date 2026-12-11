// @file main.cpp
// @brief Operational Arduino Mega 2560 cooperative scheduler and Pi serial bridge.
#include <Arduino.h>
#include <avr/wdt.h>
#include "behaviors/blue_guard.h"
#include "control/motion.h"
#include "drivers/hardware.h"
#include "link/serial_protocol.h"

using namespace rescue;
using protocol::MessageType;

namespace {

config::Calibration calibration;
drivers::Measurements measurements;
drivers::WireMux mux(config::TODO_TCA9548A_ADDRESS);
drivers::SensorArray sensors(mux, calibration);
drivers::MotorDriver motor(calibration);
drivers::Button button;
drivers::PowerSwitch powerSwitch;
drivers::IdentificationLight light;
drivers::KitDispenser dispenser;
link::SerialProtocol serial;
link::MapMirror mirror;
behaviors::BlueGuard blueGuard;

void emitEvent(control::Event type, uint8_t data);
control::MotionController motion(motor, calibration, emitEvent);

uint32_t lastPi = 0;
uint32_t lastControl = 0;
uint32_t lastSensor = 0;
uint32_t lastTelemetry = 0;
uint32_t restoreSession = 0;
uint8_t activeSequence = 0;
uint8_t activeType = 0;
uint8_t lastRequest = 0;
uint8_t lastRequestType = 0;
uint16_t lastRequestCrc = 0;
int16_t activeTurn = 0;
bool started = false;
bool runLocked = false;
bool pendingCompletion = false;

// Preserve MCUSR across bootloader/reset so the Pi can distinguish WDRF vs PORF/BORF.
uint8_t resetCause __attribute__((section(".noinit")));
void captureReset() __attribute__((naked, section(".init3")));
void captureReset() {
    resetCause = MCUSR;
    MCUSR = 0;
    wdt_disable();
}

int freeRam() {
    extern int __heap_start;
    extern int* __brkval;
    int local = 0;
    return int(&local) - int(__brkval ? __brkval : &__heap_start);
}

void emitEvent(control::Event type, uint8_t data) {
    if (data == 1 &&
        (type == control::Event::RampUp || type == control::Event::RampDown)) {
        mirror.levelChanged(type == control::Event::RampUp ? 1 : -1);
    }
    if (type == control::Event::TileEntered) {
        mirror.moved();
    }
    if (type == control::Event::KitReleased) {
        mirror.consumedKit();
    }
    const uint8_t payload[] = {uint8_t(type), data};
    serial.send(MessageType::MSG_EVENT, payload, 2);
}

void stopAll() {
    motion.stop();
    motor.stop();
    light.off();
    dispenser.cancel();
    pendingCompletion = false;
}

void complete(bool success, uint8_t reason = 0) {
    if (success) {
        serial.done(activeSequence);
    } else {
        serial.fail(activeSequence, reason);
    }
    pendingCompletion = false;
}

bool handleRestore(const link::Frame& frame) {
    if (frame.type == MessageType::MSG_RESTORE_BEGIN) {
        stopAll();
        started = false;
        if (frame.payloadSize == 12) {
            restoreSession = link::read32(frame.payload);
        }
        const bool ok = frame.payloadSize == 12 &&
                        mirror.begin(link::read32(frame.payload + 4),
                                     link::read32(frame.payload + 8));
        if (ok) {
            serial.done(frame.sequence);
        } else {
            serial.fail(frame.sequence, uint8_t(control::Failure::RestoreError));
        }
        return true;
    }
    if (frame.type == MessageType::MSG_RESTORE_CHUNK) {
        const bool ok = frame.payloadSize >= 8 &&
                        link::read32(frame.payload) == restoreSession &&
                        mirror.chunk(link::read32(frame.payload + 4),
                                     frame.payload + 8, frame.payloadSize - 8);
        if (ok) {
            serial.done(frame.sequence);
        } else {
            serial.fail(frame.sequence, uint8_t(control::Failure::RestoreError));
        }
        return true;
    }
    if (frame.type == MessageType::MSG_RESTORE_END) {
        const bool ok = frame.payloadSize == 8 &&
                        link::read32(frame.payload) == restoreSession &&
                        mirror.end(link::read32(frame.payload + 4));
        if (ok) {
            serial.done(frame.sequence);
            serial.send(MessageType::MSG_READY);
        } else {
            serial.fail(frame.sequence, uint8_t(control::Failure::RestoreError));
        }
        return true;
    }
    return false;
}

bool handleCalibration(const link::Frame& frame, uint32_t now) {
    if (frame.type == MessageType::MSG_CONFIG_SET) {
        const bool ok = frame.payloadSize == 2 && frame.payload[0] == 0 &&
                        mirror.setHeading(frame.payload[1]) && motor.stopped();
        if (ok) {
            serial.done(frame.sequence);
        } else {
            serial.fail(frame.sequence, uint8_t(control::Failure::InvalidPayload));
        }
        return true;
    }
    if (frame.type != MessageType::MSG_CALIBRATE) {
        return false;
    }
    if (runLocked || !motor.stopped()) {
        serial.fail(frame.sequence, uint8_t(control::Failure::RunLocked));
        return true;
    }
    if (frame.payloadSize != 1 || frame.payload[0] > 3) {
        serial.fail(frame.sequence, uint8_t(control::Failure::InvalidPayload));
        return true;
    }
    const uint8_t what = frame.payload[0];
    if (what == 0) {
        if (!measurements.imuValid) {
            serial.fail(frame.sequence, uint8_t(control::Failure::HardwareMissing));
            return true;
        }
        sensors.calibrateGyro();
        activeSequence = frame.sequence;
        activeType = uint8_t(frame.type);
        pendingCompletion = true;
        return true;
    }
    const bool floorStale = !measurements.floorValid ||
                            (now - measurements.floorAt > config::SENSOR_STALE_MS);
    if (what < 3 && floorStale) {
        serial.fail(frame.sequence, uint8_t(control::Failure::SensorLost));
        return true;
    }
    if (what == 1) {
        calibration.floorBlackClear = sensors.floorSample().clear + 10;
    } else if (what == 2) {
        calibration.floorSilverClear = sensors.floorSample().clear;
    } else {
        drivers::CalibrationStore::save(calibration);
    }
    serial.done(frame.sequence);
    return true;
}

void handleAction(const link::Frame& frame, uint32_t now) {
    const bool isMotion = frame.type == MessageType::MSG_MOVE_TILE ||
                          frame.type == MessageType::MSG_TURN;
    if (isMotion && !blueGuard.permitsMovement()) {
        serial.fail(frame.sequence, uint8_t(control::Failure::Unsafe));
        return;
    }
    if (!started || !mirror.ready()) {
        serial.fail(frame.sequence, uint8_t(control::Failure::Unsafe));
        return;
    }
    if (pendingCompletion) {
        serial.fail(frame.sequence, uint8_t(control::Failure::Busy));
        return;
    }
    activeSequence = frame.sequence;
    activeType = uint8_t(frame.type);
    bool accepted = false;
    if (frame.type == MessageType::MSG_MOVE_TILE &&
        frame.payloadSize == 7 && frame.payload[0] == 1) {
        const int16_t tx = int16_t(link::read16(frame.payload + 1));
        const int16_t ty = int16_t(link::read16(frame.payload + 3));
        const int16_t tz = int16_t(link::read16(frame.payload + 5));
        accepted = mirror.setDestination(tx, ty, tz) &&
                   mirror.canMove() && motion.move(now, measurements);
    } else if (frame.type == MessageType::MSG_TURN && frame.payloadSize == 2) {
        activeTurn = int16_t(link::read16(frame.payload));
        accepted = mirror.heading() < 4 && motion.turn(activeTurn, now, measurements);
    } else if (frame.type == MessageType::MSG_LED &&
               frame.payloadSize == 1 && motor.stopped()) {
        accepted = light.start(frame.payload[0], now);
        if (accepted && frame.payload[0] == 0) {
            serial.done(frame.sequence);
            return;
        }
    } else if (frame.type == MessageType::MSG_DEPLOY_KIT &&
               frame.payloadSize == 2 && motor.stopped() &&
               frame.payload[0] <= mirror.kits()) {
        accepted = dispenser.start(frame.payload[0], frame.payload[1], now);
    }
    if (accepted) {
        pendingCompletion = true;
    } else {
        const auto err = motion.error() == control::Failure::None
                             ? control::Failure::Unsafe
                             : motion.error();
        serial.fail(frame.sequence, uint8_t(err));
    }
}

void dispatchCommand(const link::Frame& frame, uint32_t now) {
    lastPi = now;
    if (frame.type == MessageType::MSG_HEARTBEAT ||
        frame.type == MessageType::MSG_PING) {
        serial.send(MessageType::MSG_HEARTBEAT_ACK);
        return;
    }
    if (frame.type == MessageType::MSG_ACK) {
        if (frame.payloadSize == 1) {
            serial.acknowledge(frame.payload[0]);
        }
        return;
    }
    const uint16_t fingerprint = link::crc16Ccitt(frame.payload, frame.payloadSize);
    if (frame.sequence == lastRequest &&
        uint8_t(frame.type) == lastRequestType &&
        fingerprint == lastRequestCrc) {
        serial.ack(frame.sequence);
        serial.replay(frame.sequence);
        return;
    }
    lastRequest = frame.sequence;
    lastRequestType = uint8_t(frame.type);
    lastRequestCrc = fingerprint;
    serial.ack(frame.sequence);
    if (frame.type == MessageType::MSG_STOP) {
        stopAll();
        serial.done(frame.sequence);
        return;
    }
    if (handleRestore(frame) || handleCalibration(frame, now)) {
        return;
    }
    handleAction(frame, now);
}

void sendTelemetry(uint32_t now) {
    uint8_t payload[32]{};
    for (uint8_t i = 0; i < 4; ++i) {
        const bool stale = (now - measurements.tofAt[i]) > config::SENSOR_STALE_MS;
        link::write16(payload + i * 2, stale ? -1 : measurements.tof[i]);
    }
    link::write16(payload + 8, int16_t(measurements.yaw * 100));
    link::write16(payload + 10, int16_t(measurements.pitch * 100));
    link::write16(payload + 12, int16_t(measurements.roll * 100));
    payload[14] = uint8_t(measurements.floor);
    link::write16(payload + 15, uint16_t(measurements.current * 1000));
    payload[17] = (measurements.imuValid ? 1 : 0) |
                  (measurements.floorValid ? 2 : 0);
    link::write16(payload + 18, freeRam());
    payload[20] = mirror.heading();
    payload[21] = started;
    payload[22] = motor.stopped();
    payload[23] = config::HARDWARE_CONFIRMED;
    const auto rawFloor = sensors.floorSample();
    link::write16(payload + 24, rawFloor.red);
    link::write16(payload + 26, rawFloor.green);
    link::write16(payload + 28, rawFloor.blue);
    link::write16(payload + 30, rawFloor.clear);
    serial.send(MessageType::MSG_TELEMETRY, payload, sizeof(payload));
}

}  // namespace

void setup() {
    Serial.begin(config::SERIAL_BAUD);
    drivers::CalibrationStore::load(calibration);
    motor.begin();
    button.begin();
    powerSwitch.begin();
    light.begin();
    dispenser.begin();
    sensors.begin();
    uint32_t boots = 0;
    EEPROM.get(256, boots);
    if (boots == 0xFFFFFFFFUL) {
        boots = 0;
    }
    ++boots;
    EEPROM.put(256, boots);
    uint8_t payload[7] = {resetCause, protocol::VERSION, 0};
    for (uint8_t i = 0; i < 4; ++i) {
        payload[3 + i] = uint8_t(boots >> (8 * i));
    }
    serial.send(MessageType::MSG_BOOT, payload, sizeof(payload));
    serial.log(config::HARDWARE_CONFIRMED ? "BOOT_SAFE"
                                          : "TODO_HARDWARE: MOTORS_DISABLED");
    lastPi = millis();
    wdt_enable(WDTO_1S);
}

void loop() {
    const uint32_t now = millis();
    link::Frame frame;
    if (serial.read(frame)) {
        dispatchCommand(frame, now);
    }
    serial.tick();
    const bool linkLost = (now - lastPi > protocol::HEARTBEAT_TIMEOUT_MS) ||
                          powerSwitch.cut() || serial.fault();
    if (linkLost) {
        if (pendingCompletion) {
            complete(false, uint8_t(control::Failure::Unsafe));
        }
        stopAll();
        started = false;
    }
    if (button.pressed(now)) {
        if (mirror.ready()) {
            started = true;
            runLocked = true;
        }
        serial.send(MessageType::MSG_BUTTON_PRESSED);
    }
    if (now - lastSensor >= config::SENSOR_PERIOD_MS) {
        lastSensor = now;
        sensors.tick(now, measurements);
    }
    if (now - lastControl >= config::CONTROL_PERIOD_MS) {
        lastControl = now;
        if (measurements.floorValid) {
            blueGuard.observe(measurements.floor == drivers::Floor::Blue,
                              motor.stopped(), now);
        }
        if (motion.tick(now, measurements) && pendingCompletion) {
            if (motion.error() == control::Failure::None &&
                activeType == uint8_t(MessageType::MSG_TURN)) {
                mirror.turned(activeTurn);
            }
            complete(motion.error() == control::Failure::None,
                     uint8_t(motion.error()));
        }
        motor.tick(measurements);
        if (measurements.fault || measurements.current > calibration.maxCurrentAmps) {
            if (pendingCompletion) {
                complete(false, uint8_t(control::Failure::Fault));
            }
            stopAll();
            started = false;
        }
        if (pendingCompletion &&
            activeType == uint8_t(MessageType::MSG_CALIBRATE) &&
            !sensors.calibrating()) {
            complete(true);
        }
        if (light.tick(now) && pendingCompletion) {
            complete(true);
        }
        bool released = false;
        if (dispenser.tick(now, released) && pendingCompletion) {
            complete(true);
        }
        if (released) {
            emitEvent(control::Event::KitReleased, 1);
        }
    }
    if (now - lastTelemetry >= config::TELEMETRY_PERIOD_MS) {
        lastTelemetry = now;
        sendTelemetry(now);
    }
    wdt_reset();
}
