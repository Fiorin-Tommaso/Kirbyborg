// @file actuators.h
// @brief Non-blocking drivers for start button, power-cut sense, LED, and kit servo.
#pragma once

#include <Arduino.h>
#include <Servo.h>
#include "config.h"

namespace rescue::drivers {

class Button {
public:
    void begin() {
        if (config::HW_BUTTON_CONFIRMED && TODO_PIN_START_BUTTON >= 0) {
            pinMode(TODO_PIN_START_BUTTON, INPUT_PULLUP);
        }
    }

    bool pressed(uint32_t now) {
        if (!config::HW_BUTTON_CONFIRMED || TODO_PIN_START_BUTTON < 0) {
            return false;
        }
        const bool reading = digitalRead(TODO_PIN_START_BUTTON) == LOW;
        if (reading != raw_) {
            raw_ = reading;
            changed_ = now;
        }
        if (now - changed_ >= config::BUTTON_DEBOUNCE_MS && stable_ != raw_) {
            stable_ = raw_;
            return stable_;
        }
        return false;
    }

private:
    bool raw_{};
    bool stable_{};
    uint32_t changed_{};
};

class PowerSwitch {
public:
    void begin() {
        if (TODO_PIN_POWER_CUT_SENSE >= 0) {
            pinMode(TODO_PIN_POWER_CUT_SENSE, INPUT_PULLUP);
        }
    }

    bool cut() const {
        return TODO_PIN_POWER_CUT_SENSE >= 0 &&
               digitalRead(TODO_PIN_POWER_CUT_SENSE) == LOW;
    }
};

class IdentificationLight {
public:
    bool begin() {
        if (!config::HW_LED_CONFIRMED || TODO_PIN_IDENTIFICATION_LIGHT < 0) {
            return false;
        }
        pinMode(TODO_PIN_IDENTIFICATION_LIGHT, OUTPUT);
        off();
        return true;
    }

    bool start(uint8_t mode, uint32_t now) {
        if (!config::HW_LED_CONFIRMED || TODO_PIN_IDENTIFICATION_LIGHT < 0 || mode > 2) {
            return false;
        }
        mode_ = mode;
        since_ = now;
        tick(now);
        return true;
    }

    bool tick(uint32_t now) {
        if (!config::HW_LED_CONFIRMED || TODO_PIN_IDENTIFICATION_LIGHT < 0) {
            return false;
        }
        const uint32_t elapsed = now - since_;
        // Add LIGHT_MARGIN_MS so loop jitter cannot clip the mandatory 5 s window.
        if (mode_ && elapsed >= config::LIGHT_DURATION_MS + config::LIGHT_MARGIN_MS) {
            off();
            return true;
        }
        const bool blinkOn = (elapsed / config::LIGHT_HALF_PERIOD_MS) % 2 == 0;
        const bool lit = (mode_ == 1) || (mode_ == 2 && blinkOn);
        digitalWrite(TODO_PIN_IDENTIFICATION_LIGHT, lit ? HIGH : LOW);
        return false;
    }

    void off() {
        mode_ = 0;
        if (TODO_PIN_IDENTIFICATION_LIGHT >= 0) {
            digitalWrite(TODO_PIN_IDENTIFICATION_LIGHT, LOW);
        }
    }

    bool active() const { return mode_ != 0; }

private:
    uint8_t mode_{};
    uint32_t since_{};
};

class KitDispenser {
public:
    bool begin() {
        if (!config::HW_SERVO_CONFIRMED || TODO_PIN_SERVO < 0) {
            return false;
        }
        servo_.attach(TODO_PIN_SERVO);
        servo_.write(config::SERVO_HOME_DEG);
        return true;
    }

    // side 0 = left, 1 = right (single servo, pusher in the middle).
    bool start(uint8_t count, uint8_t side, uint32_t now) {
        const bool sideOk = side == 0 || (side == 1 && config::TODO_DISPENSER_BOTH_SIDES);
        if (!config::HW_SERVO_CONFIRMED || TODO_PIN_SERVO < 0 ||
            count == 0 || !sideOk || remaining_ != 0) {
            return false;
        }
        remaining_ = count;
        side_ = side;
        phase_ = 1;
        since_ = now;
        servo_.write(releaseAngle());
        return true;
    }

    bool tick(uint32_t now, bool& kitReleased) {
        kitReleased = false;
        if (!remaining_) {
            return false;
        }
        if (phase_ == 1 && now - since_ >= config::SERVO_RELEASE_MS) {
            servo_.write(config::SERVO_HOME_DEG);
            since_ = now;
            phase_ = 2;
            kitReleased = true;
        } else if (phase_ == 2 && now - since_ >= config::SERVO_HOME_MS) {
            --remaining_;
            if (!remaining_) {
                phase_ = 0;
                return true;
            }
            phase_ = 1;
            since_ = now;
            servo_.write(releaseAngle());
        }
        return false;
    }

    void cancel() {
        remaining_ = 0;
        phase_ = 0;
        if (TODO_PIN_SERVO >= 0) {
            servo_.write(config::SERVO_HOME_DEG);
        }
    }

    bool active() const { return remaining_ != 0; }

private:
    uint8_t releaseAngle() const {
        return side_ == 1 ? config::SERVO_RELEASE_RIGHT_DEG : config::SERVO_RELEASE_LEFT_DEG;
    }

    Servo servo_;
    uint8_t side_{};
    uint8_t remaining_{};
    uint8_t phase_{};
    uint32_t since_{};
};

}  // namespace rescue::drivers
