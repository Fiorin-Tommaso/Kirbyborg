// @file i2c_mux.h
// @brief TCA9548A I2C multiplexer abstraction and cached channel selection.
#pragma once

#include <Arduino.h>
#include <TCA9548.h>
#include <Wire.h>

namespace rescue::drivers {

class I2CMux {
public:
    virtual bool select(int8_t channel) = 0;
    virtual void invalidate() = 0;
    virtual ~I2CMux() = default;
};

// Direct Wire implementation avoids library state drift on bus timeout recovery.
class WireMux : public I2CMux {
public:
    explicit WireMux(uint8_t address) : address_(address) {}

    bool select(int8_t channel) override {
        if (channel < -1 || channel > 7) {
            return false;
        }
        if (channel == active_) {
            return true;
        }
        Wire.beginTransmission(address_);
        Wire.write(channel < 0 ? 0 : uint8_t(1 << channel));
        if (Wire.endTransmission() != 0) {
            active_ = -2;
            return false;
        }
        active_ = channel;
        return true;
    }

    void invalidate() override { active_ = -2; }

private:
    uint8_t address_;
    int8_t active_{-2};
};

class LibraryMux : public I2CMux {
public:
    explicit LibraryMux(uint8_t address) : driver_(address) {}
    bool begin() { return driver_.begin(); }

    bool select(int8_t channel) override {
        if (channel < -1 || channel > 7) {
            return false;
        }
        if (channel == active_) {
            return true;
        }
        const uint8_t mask = channel < 0 ? 0 : uint8_t(1 << channel);
        if (!driver_.setChannelMask(mask)) {
            return false;
        }
        active_ = channel;
        return true;
    }

    void invalidate() override { active_ = -2; }

private:
    TCA9548 driver_;
    int8_t active_{-2};
};

}  // namespace rescue::drivers
