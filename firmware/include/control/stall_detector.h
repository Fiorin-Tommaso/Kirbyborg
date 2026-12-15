// @file stall_detector.h
// @brief Software stall detection for a PCB without M2FB (and optional M1FB/SF).
// Originally written by Denis Gaspari on feature/hardware-integration (option A).
#pragma once

#include <math.h>
#include <stdint.h>
#include <stdlib.h>

namespace rescue::control {

class SoftwareStallDetector {
public:
    static constexpr int16_t MIN_ACTIVE_PWM = 35;
    static constexpr float MIN_TURN_RATE_DEG_S = 2.0f;
    static constexpr int16_t MAX_RELIABLE_TOF_MM = 1200;
    static constexpr int16_t MIN_TOF_PROGRESS_MM = 4;

    void reset(uint32_t now, int16_t frontTof) {
        stalledSince_ = now;
        lastFrontTof_ = frontTof;
    }

    // Moving: the tracks push (pwm high) but the front distance does not change.
    bool observeMove(uint32_t now, int16_t avgPwmAbs, int16_t frontTof, bool frontValid,
                     uint16_t minDurationMs) {
        if (avgPwmAbs < MIN_ACTIVE_PWM || !frontValid || frontTof <= 0 ||
            frontTof > MAX_RELIABLE_TOF_MM) {
            stalledSince_ = now;
            lastFrontTof_ = frontTof;
            return false;
        }
        if (lastFrontTof_ <= 0 || abs(frontTof - lastFrontTof_) >= MIN_TOF_PROGRESS_MM) {
            stalledSince_ = now;
            lastFrontTof_ = frontTof;
            return false;
        }
        return uint32_t(now - stalledSince_) >= minDurationMs;
    }

    // Turning: the tracks push but the gyro sees no rotation.
    bool observeTurn(uint32_t now, int16_t turnPwmAbs, float yawRateDegPerSec, bool imuValid,
                     uint16_t minDurationMs) {
        if (turnPwmAbs < MIN_ACTIVE_PWM || !imuValid ||
            fabsf(yawRateDegPerSec) >= MIN_TURN_RATE_DEG_S) {
            stalledSince_ = now;
            return false;
        }
        return uint32_t(now - stalledSince_) >= minDurationMs;
    }

private:
    uint32_t stalledSince_{};
    int16_t lastFrontTof_{-1};
};

}  // namespace rescue::control
