// @file motion.h
// @brief Non-blocking motion controller for tile travel, turns, black retreat, and blue wait.
#pragma once

#include <Arduino.h>
#include "drivers/hardware.h"
#include "pid.h"

namespace rescue::control {

enum class MotionState : uint8_t { Idle, Moving, Turning, Retreating, BlueWait, Failed };
enum class Event : uint8_t {
    TileEntered = 1, RampUp, RampDown, Stairs, SpeedBump,
    BlackAvoided, BlueWaitDone, Stall, KitReleased
};
enum class Failure : uint8_t {
    None, Unsafe = 1, HardwareMissing, Busy, Timeout, SensorLost,
    Fault, InvalidPayload, RestoreError, RunLocked, Black, HeadingUnknown
};
using EventCallback = void (*)(Event, uint8_t);

class Odometry {
public:
    virtual void reset() = 0;
    virtual void update(float speed, float dt) = 0;
    virtual float distance() const = 0;
    virtual ~Odometry() = default;
};

class CalibratedTimedOdometry : public Odometry {
public:
    void reset() override { distance_ = 0; }
    void update(float speed, float dt) override { distance_ += speed * dt; }
    float distance() const override { return distance_; }

private:
    float distance_{};
};

class MotionController {
public:
    MotionController(drivers::MotorDriver& motor, config::Calibration& c, EventCallback callback)
        : motor_(motor), c_(c), pid_(c.headingKp, c.headingKi, c.headingKd), event_(callback) {}

    bool move(uint32_t now, const drivers::Measurements& m) {
        if (!prerequisites(m, now)) {
            return false;
        }
        state_ = MotionState::Moving;
        since_ = now;
        last_ = now;
        heading_ = m.yaw;
        startFront_ = m.tof[0];
        odometry_.reset();
        pid_.reset();
        error_ = Failure::None;
        lastStep_ = 0;
        ramping_ = false;
        rampHeight_ = 0;
        yawDriftSince_ = 0;
        prevWallLeft_ = m.tof[3] > 0 && uint16_t(m.tof[3]) < config::TILE_MM;
        prevWallRight_ = m.tof[1] > 0 && uint16_t(m.tof[1]) < config::TILE_MM;
        return true;
    }

    bool turn(int16_t degrees, uint32_t now, const drivers::Measurements& m) {
        const bool validAngle = degrees == 90 || degrees == -90 ||
                                degrees == 180 || degrees == -180;
        if (!prerequisites(m, now) || !validAngle) {
            return false;
        }
        state_ = MotionState::Turning;
        since_ = now;
        last_ = now;
        heading_ = normalizeAngle(m.yaw + degrees);
        pid_.reset();
        settled_ = 0;
        error_ = Failure::None;
        return true;
    }

    bool tick(uint32_t now, const drivers::Measurements& m) {
        if (!active()) {
            return false;
        }
        const float dt = (now - last_) * 0.001f;
        last_ = now;
        if (m.fault || m.current > c_.maxCurrentAmps) {
            event_(Event::Stall, 0);
            fail(Failure::Fault);
            return true;
        }
        if (sensorsStale(now, m)) {
            fail(Failure::SensorLost);
            return true;
        }
        if (state_ == MotionState::BlueWait) {
            motor_.stop();
            if (now - since_ >= config::BLUE_WAIT_MS) {
                event_(Event::BlueWaitDone, 0);
                state_ = MotionState::Idle;
                return true;
            }
            return false;
        }
        if (state_ == MotionState::Turning) {
            return tickTurning(now, dt, m);
        }
        if (state_ == MotionState::Retreating) {
            return tickRetreating(now, m);
        }
        return tickMoving(now, dt, m);
    }

    void stop() {
        motor_.stop();
        state_ = MotionState::Idle;
    }

    bool active() const {
        return state_ != MotionState::Idle && state_ != MotionState::Failed;
    }

    Failure error() const { return error_; }
    MotionState state() const { return state_; }

private:
    bool sensorsStale(uint32_t now, const drivers::Measurements& m) const {
        return !m.imuValid || (now - m.imuAt > config::SENSOR_STALE_MS) ||
               !m.floorValid || (now - m.floorAt > config::SENSOR_STALE_MS) ||
               m.tof[0] <= 0 || (now - m.tofAt[0] > config::SENSOR_STALE_MS);
    }

    bool tickTurning(uint32_t now, float dt, const drivers::Measurements& m) {
        if (now - since_ > config::TURN_TIMEOUT_MS) {
            fail(Failure::Timeout);
            return true;
        }
        const float error = normalizeAngle(heading_ - m.yaw);
        if (fabsf(error) < c_.turnToleranceDegrees) {
            motor_.stop();
            if (!settled_) {
                settled_ = now;
            }
            if (now - settled_ >= 200) {
                state_ = MotionState::Idle;
                return true;
            }
        } else {
            settled_ = 0;
            const int16_t output = pid_.update(error, dt, c_.maxPwm);
            motor_.target(-output, output);
        }
        return false;
    }

    bool tickRetreating(uint32_t now, const drivers::Measurements& m) {
        if (now - since_ >= retreatMs_) {
            motor_.stop();
            event_(Event::BlackAvoided, 0);
            fail(Failure::Black);
            return true;
        }
        if (m.tof[2] <= 0 || uint16_t(m.tof[2]) <= c_.obstacleStopMm ||
            (now - m.tofAt[2] > config::SENSOR_STALE_MS)) {
            fail(Failure::Unsafe);
            return true;
        }
        motor_.target(-c_.rampPwm, -c_.rampPwm);
        return false;
    }

    void updateRampAndBumps(uint32_t now, float dt, const drivers::Measurements& m, bool ramp) {
        if (ramp && !ramping_) {
            ramping_ = true;
            rampSign_ = m.pitch > 0 ? 1 : 2;
            rampHeight_ = 0;
        }
        if (ramp) {
            const float v = c_.speedMmPerSecond * float(c_.rampPwm) / c_.maxPwm;
            rampHeight_ += v * sinf(m.pitch * DEG_TO_RAD) * dt;
        }
        if (!ramp && ramping_) {
            ramping_ = false;
            const bool levelOk = c_.levelTransitionHeightMm > 0 &&
                                 fabsf(rampHeight_) >= c_.levelTransitionHeightMm;
            event_(rampSign_ == 1 ? Event::RampUp : Event::RampDown, levelOk ? 1 : 0);
        }
        if (fabsf(m.accelerationZ) > c_.bumpAcceleration && now - lastBump_ > 300) {
            event_(Event::SpeedBump, 0);
            if (lastStep_ && now - lastStep_ < 1500) {
                event_(Event::Stairs, 0);
            }
            lastStep_ = now;
            lastBump_ = now;
        }
    }

    bool tickMoving(uint32_t now, float dt, const drivers::Measurements& m) {
        if (m.floor == drivers::Floor::Black) {
            motor_.stop();
            state_ = MotionState::Retreating;
            const bool canRetreat = c_.reverseSpeedMmPerSecond > 0 && m.tof[2] > 0 &&
                                    uint16_t(m.tof[2]) > c_.blackBrakeMarginMm &&
                                    (now - m.tofAt[2] <= config::SENSOR_STALE_MS);
            if (!canRetreat) {
                event_(Event::BlackAvoided, 0);
                fail(Failure::Black);
                return true;
            }
            const float retreatSec = (odometry_.distance() + c_.blackBrakeMarginMm) /
                                     c_.reverseSpeedMmPerSecond;
            retreatMs_ = uint16_t(limit(retreatSec * 1000.0f, 0, config::MOTION_TIMEOUT_MS));
            since_ = now;
            return false;
        }
        if (m.floor == drivers::Floor::Unknown || now - since_ > config::MOTION_TIMEOUT_MS) {
            fail(Failure::Timeout);
            return true;
        }
        if (m.tof[0] > 0 && uint16_t(m.tof[0]) < c_.obstacleStopMm) {
            fail(Failure::Unsafe);
            return true;
        }
        const bool ramp = fabsf(m.pitch) > c_.rampPitchDegrees;
        if (ramp && !config::TODO_RAMP_CALIBRATED) {
            fail(Failure::HardwareMissing);
            return true;
        }
        updateRampAndBumps(now, dt, m, ramp);
        const float speed = c_.speedMmPerSecond *
                            (ramp ? float(c_.rampPwm) / c_.maxPwm : 1.0f);
        odometry_.update(speed, dt);
        float distance = fuseDistance(now, m, ramp);
        // Indirect M2 stall detection (M2FB is absent on schematic U3).
        if (fabsf(normalizeAngle(heading_ - m.yaw)) > 15.0f && !ramp) {
            if (!yawDriftSince_) {
                yawDriftSince_ = now;
            }
            if (now - yawDriftSince_ >= config::STALL_DURATION_MS) {
                event_(Event::Stall, 0);
                fail(Failure::Fault);
                return true;
            }
        } else {
            yawDriftSince_ = 0;
        }
        if (distance >= config::TILE_MM && !ramp) {
            motor_.stop();
            event_(Event::TileEntered, uint8_t(m.floor));
            if (m.floor == drivers::Floor::Blue) {
                state_ = MotionState::BlueWait;
                since_ = now;
                return false;
            }
            state_ = MotionState::Idle;
            return true;
        }
        applyWallCorrection(now, dt, m, ramp);
        return false;
    }

    float fuseDistance(uint32_t now, const drivers::Measurements& m, bool ramp) {
        float distance = odometry_.distance();
        if (startFront_ > 0 && m.tof[0] > 0 &&
            (now - m.tofAt[0] < config::SENSOR_STALE_MS) && !ramp) {
            const float measured = startFront_ - m.tof[0];
            if (fabsf(measured - distance) < config::TILE_MM / 3) {
                distance = 0.7f * measured + 0.3f * distance;
            }
        }
        const bool wallL = m.tof[3] > 0 && (now - m.tofAt[3] < config::SENSOR_STALE_MS) &&
                           uint16_t(m.tof[3]) < config::TILE_MM;
        const bool wallR = m.tof[1] > 0 && (now - m.tofAt[1] < config::SENSOR_STALE_MS) &&
                           uint16_t(m.tof[1]) < config::TILE_MM;
        const bool wallEnded = (prevWallLeft_ && !wallL && m.tof[3] > int16_t(config::TILE_MM + 60)) ||
                               (prevWallRight_ && !wallR && m.tof[1] > int16_t(config::TILE_MM + 60));
        if (wallEnded && distance > config::TILE_MM * 0.45f && distance < config::TILE_MM * 0.85f) {
            distance = 0.5f * distance + 0.5f * (config::TILE_MM * 0.65f);
        }
        prevWallLeft_ = wallL;
        prevWallRight_ = wallR;
        return distance;
    }

    void applyWallCorrection(uint32_t now, float dt, const drivers::Measurements& m, bool ramp) {
        const bool wallL = m.tof[3] > 0 && (now - m.tofAt[3] < config::SENSOR_STALE_MS) &&
                           uint16_t(m.tof[3]) < config::TILE_MM;
        const bool wallR = m.tof[1] > 0 && (now - m.tofAt[1] < config::SENSOR_STALE_MS) &&
                           uint16_t(m.tof[1]) < config::TILE_MM;
        const bool corridorValid = wallL && wallR &&
                                   abs((m.tof[1] + m.tof[3]) - int16_t(config::TILE_MM)) < 80;
        if (corridorValid && !ramp && fabsf(m.pitch) < 2.0f &&
            fabsf(m.accelerationZ) < c_.bumpAcceleration) {
            const float nearest90 = roundf(heading_ / 90.0f) * 90.0f;
            const float centerBias = float(m.tof[3] - m.tof[1]) * 0.05f;
            const float targetH = normalizeAngle(nearest90 + limit(centerBias, -4.0f, 4.0f));
            heading_ = normalizeAngle(
                heading_ + limit(normalizeAngle(targetH - heading_), -0.25f, 0.25f));
        }
        float correction = pid_.update(normalizeAngle(heading_ - m.yaw), dt, c_.maxPwm / 2);
        if (wallL && wallR) {
            correction += c_.wallKp * (m.tof[3] - m.tof[1]);
        }
        const int16_t pwm = ramp ? c_.rampPwm : c_.maxPwm;
        motor_.target(pwm - int16_t(correction), pwm + int16_t(correction));
    }

    bool prerequisites(const drivers::Measurements& m, uint32_t now) {
        if (active()) {
            error_ = Failure::Busy;
            return false;
        }
        if (!motor_.enabled() || !config::TODO_GEOMETRY_CALIBRATED) {
            error_ = Failure::HardwareMissing;
            return false;
        }
        if (sensorsStale(now, m) || m.floor == drivers::Floor::Black) {
            error_ = Failure::SensorLost;
            return false;
        }
        return true;
    }

    void fail(Failure reason) {
        motor_.stop();
        state_ = MotionState::Failed;
        error_ = reason;
    }

    drivers::MotorDriver& motor_;
    config::Calibration& c_;
    Pid pid_;
    EventCallback event_;
    CalibratedTimedOdometry odometry_;
    MotionState state_{MotionState::Idle};
    Failure error_{Failure::None};
    uint32_t since_{};
    uint32_t last_{};
    uint32_t settled_{};
    uint32_t lastBump_{};
    uint32_t lastStep_{};
    uint32_t yawDriftSince_{};
    uint16_t retreatMs_{};
    float heading_{};
    float rampHeight_{};
    int16_t startFront_{-1};
    bool ramping_{};
    bool prevWallLeft_{};
    bool prevWallRight_{};
    uint8_t rampSign_{};
};

}  // namespace rescue::control
