// @file motion.h
// @brief Non-blocking motion controller: tile travel, turns, front-wall alignment,
//        black retreat and blue wait for a tracked robot without rear ToF and encoders.
//
// Conventions (see imu_frame.h / drive_mix.h): yaw and turn angles are CLOCKWISE positive,
// matching the Pi (heading N=0 -> E=1 is +90). Track commands are (left, right), + = forward.
#pragma once

#include <Arduino.h>
#include "drivers/hardware.h"
#include "drive_mix.h"
#include "pid.h"
#include "stall_detector.h"

namespace rescue::control {

enum class MotionState : uint8_t { Idle, Moving, Turning, Retreating, Aligning, BlueWait, Failed };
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
        start(MotionState::Moving, now);
        heading_ = gridHeading(m.yaw);
        startFront_ = (m.tof[0] > 0 && m.tof[0] <= config::TOF_RELIABLE_MAX_MM) ? m.tof[0] : -1;
        odometry_.reset();
        lastStep_ = 0;
        ramping_ = false;
        rampHeight_ = 0;
        yawDriftSince_ = 0;
        stall_.reset(now, m.tof[0]);
        prevWallLeft_ = sideWall(now, m, 3);
        prevWallRight_ = sideWall(now, m, 1);
        return true;
    }

    // degrees: +90 = clockwise (right), -90 = counter-clockwise (left), +-180.
    bool turn(int16_t degrees, uint32_t now, const drivers::Measurements& m) {
        const bool validAngle = degrees == 90 || degrees == -90 ||
                                degrees == 180 || degrees == -180;
        if (!validAngle || !prerequisites(m, now)) {
            if (!validAngle) error_ = Failure::InvalidPayload;
            return false;
        }
        start(MotionState::Turning, now);
        heading_ = normalizeAngle(gridHeading(m.yaw) + degrees);
        settled_ = 0;
        stall_.reset(now, m.tof[0]);
        return true;
    }

    bool tick(uint32_t now, const drivers::Measurements& m) {
        if (!active()) {
            return false;
        }
        const float dt = (now - last_) * 0.001f;
        last_ = now;
        if (m.fault) {
            event_(Event::Stall, 0);
            fail(Failure::Fault);
            return true;
        }
        if (sensorsStale(now, m)) {
            fail(Failure::SensorLost);
            return true;
        }
        switch (state_) {
            case MotionState::BlueWait: return tickBlueWait(now);
            case MotionState::Turning: return tickTurning(now, dt, m);
            case MotionState::Retreating: return tickRetreating(now);
            case MotionState::Aligning: return tickAligning(now, m);
            default: return tickMoving(now, dt, m);
        }
    }

    void stop() {
        motor_.stop();
        state_ = MotionState::Idle;
    }

    bool active() const {
        return state_ != MotionState::Idle && state_ != MotionState::Failed;
    }

    // After a successful front-wall alignment the robot is square to the grid: the caller
    // resets the integrated yaw to the nearest right angle (removes gyro drift).
    bool takeYawSnap(float& yaw) {
        if (!yawSnapPending_) return false;
        yawSnapPending_ = false;
        yaw = yawSnap_;
        return true;
    }

    Failure error() const { return error_; }
    MotionState state() const { return state_; }

private:
    void start(MotionState state, uint32_t now) {
        state_ = state;
        since_ = now;
        last_ = now;
        pid_.reset();
        error_ = Failure::None;
    }

    // Use the nearest right angle as the target when the gyro is close to it: this removes
    // small residual errors after every turn instead of accumulating them.
    static float gridHeading(float yaw) {
        const float grid = nearestRightAngle(yaw);
        return fabsf(normalizeAngle(yaw - grid)) < 10.0f ? normalizeAngle(grid) : yaw;
    }

    static bool fresh(uint32_t now, uint32_t at) { return now - at <= config::SENSOR_STALE_MS; }

    bool sideWall(uint32_t now, const drivers::Measurements& m, uint8_t side) const {
        return m.tof[side] > 0 && fresh(now, m.tofAt[side]) &&
               uint16_t(m.tof[side]) < config::SIDE_WALL_THRESHOLD_MM;
    }

    bool frontPairValid(uint32_t now, const drivers::Measurements& m) const {
        return m.tofFront[0] > 0 && m.tofFront[1] > 0 &&
               fresh(now, m.tofFrontAt[0]) && fresh(now, m.tofFrontAt[1]) &&
               m.tofFront[0] < int16_t(config::FRONT_ALIGN_MAX_MM) &&
               m.tofFront[1] < int16_t(config::FRONT_ALIGN_MAX_MM);
    }

    int16_t frontNearest(uint32_t now, const drivers::Measurements& m) const {
        int16_t nearest = -1;
        for (uint8_t k = 0; k < 2; ++k) {
            if (m.tofFront[k] > 0 && fresh(now, m.tofFrontAt[k]) &&
                (nearest < 0 || m.tofFront[k] < nearest)) {
                nearest = m.tofFront[k];
            }
        }
        return nearest;
    }

    bool sensorsStale(uint32_t now, const drivers::Measurements& m) const {
        return !m.imuValid || !fresh(now, m.imuAt) || !m.floorValid || !fresh(now, m.floorAt) ||
               m.tof[0] <= 0 || !fresh(now, m.tofAt[0]);
    }

    bool tickBlueWait(uint32_t now) {
        motor_.stop();
        if (now - since_ >= config::BLUE_WAIT_MS) {
            event_(Event::BlueWaitDone, 0);
            state_ = MotionState::Idle;
            return true;
        }
        return false;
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
                return finishWithAlignment(now, m, MotionState::Idle);
            }
            return false;
        }
        settled_ = 0;
        const int16_t output = withDeadband(pid_.update(error, dt, c_.maxPwm), c_.minTurnPwm);
        const WheelCommand cmd = spin(output);
        motor_.target(cmd.left, cmd.right);
        if (config::SOFTWARE_STALL_ENABLED &&
            stall_.observeTurn(now, abs(output), m.yawRate, m.imuValid, config::TURN_STALL_MS)) {
            event_(Event::Stall, 0);
            fail(Failure::Fault);
            return true;
        }
        return false;
    }

    bool tickRetreating(uint32_t now) {
        if (now - since_ >= retreatMs_) {
            motor_.stop();
            event_(Event::BlackAvoided, 0);
            fail(Failure::Black);
            return true;
        }
        // No rear ToF: the robot backs up along the path it has just driven, which is known free.
        motor_.target(-c_.rampPwm, -c_.rampPwm);
        return false;
    }

    // Squares the robot to the wall in front with the two front ToF, then hands over to next.
    bool tickAligning(uint32_t now, const drivers::Measurements& m) {
        bool done = false;
        const bool pair = frontPairValid(now, m);
        if (pair) {
            const WheelCommand cmd = frontAlign(m.tofFront[0], m.tofFront[1],
                                                config::FRONT_WALL_TARGET_MM, c_.minDrivePwm,
                                                c_.maxPwm, done);
            if (!done) {
                motor_.target(cmd.left, cmd.right);
            }
        }
        if (pair && !done && now - since_ <= config::ALIGN_TIMEOUT_MS) {
            return false;
        }
        motor_.stop();
        if (done) {
            yawSnap_ = normalizeAngle(nearestRightAngle(m.yaw));
            yawSnapPending_ = fabsf(normalizeAngle(m.yaw - yawSnap_)) < 20.0f;
        }
        state_ = afterAlign_;
        since_ = now;
        return state_ == MotionState::Idle;
    }

    // Starts the front-wall alignment when a wall is right in front, otherwise goes to next.
    bool finishWithAlignment(uint32_t now, const drivers::Measurements& m, MotionState next) {
        motor_.stop();
        since_ = now;
        if (frontPairValid(now, m) && fabsf(m.pitch) < 5.0f) {
            afterAlign_ = next;
            state_ = MotionState::Aligning;
            return false;
        }
        state_ = next;
        return next == MotionState::Idle;
    }

    void updateRampAndBumps(uint32_t now, float dt, const drivers::Measurements& m, bool ramp) {
        if (ramp && !ramping_) {
            ramping_ = true;
            rampSign_ = m.pitch > 0 ? 1 : 2;  // nose up = ramp up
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

    bool startRetreat(uint32_t now) {
        motor_.stop();
        if (c_.reverseSpeedMmPerSecond <= 0) {
            event_(Event::BlackAvoided, 0);
            fail(Failure::Black);
            return true;
        }
        // Back to where this move started, plus the distance covered while braking.
        const float retreatSec = (odometry_.distance() + c_.blackBrakeMarginMm) /
                                 c_.reverseSpeedMmPerSecond;
        retreatMs_ = uint16_t(limit(retreatSec * 1000.0f, 0, config::MOTION_TIMEOUT_MS));
        state_ = MotionState::Retreating;
        since_ = now;
        return false;
    }

    bool stalled(uint32_t now, const drivers::Measurements& m, bool ramp) {
        // Indirect M2 stall (M2FB is absent on U3): the robot keeps rotating off course.
        if (fabsf(normalizeAngle(heading_ - m.yaw)) > 15.0f && !ramp) {
            if (!yawDriftSince_) {
                yawDriftSince_ = now;
            }
            if (now - yawDriftSince_ >= config::STALL_DURATION_MS) {
                return true;
            }
        } else {
            yawDriftSince_ = 0;
        }
        return config::SOFTWARE_STALL_ENABLED && !ramp &&
               stall_.observeMove(now, motor_.averagePwm(), m.tof[0], fresh(now, m.tofAt[0]),
                                  config::MOVE_STALL_MS);
    }

    bool tickMoving(uint32_t now, float dt, const drivers::Measurements& m) {
        if (m.floor == drivers::Floor::Black) {
            return startRetreat(now);
        }
        if (m.floor == drivers::Floor::Unknown) {
            fail(Failure::SensorLost);
            return true;
        }
        if (now - since_ > config::MOTION_TIMEOUT_MS) {
            fail(Failure::Timeout);
            return true;
        }
        const int16_t nearest = frontNearest(now, m);
        if (nearest > 0 && uint16_t(nearest) < c_.obstacleStopMm) {
            fail(Failure::Unsafe);
            return true;
        }
        const bool ramp = fabsf(m.pitch) > c_.rampPitchDegrees;
        updateRampAndBumps(now, dt, m, ramp);
        const float speed = c_.speedMmPerSecond * (ramp ? float(c_.rampPwm) / c_.maxPwm : 1.0f);
        odometry_.update(speed, dt);
        const float distance = fuseDistance(now, m, ramp);
        if (stalled(now, m, ramp)) {
            event_(Event::Stall, 0);
            fail(Failure::Fault);
            return true;
        }
        // Arrived: one tile travelled, or the wall in front is already at the centring distance.
        const bool wallReached = m.tof[0] > 0 && fresh(now, m.tofAt[0]) &&
                                 m.tof[0] <= int16_t(config::FRONT_WALL_TARGET_MM) &&
                                 distance > config::TILE_MM * 0.6f;
        if ((distance >= config::TILE_MM || wallReached) && !ramp) {
            motor_.stop();
            event_(Event::TileEntered, uint8_t(m.floor));
            const MotionState next =
                m.floor == drivers::Floor::Blue ? MotionState::BlueWait : MotionState::Idle;
            return finishWithAlignment(now, m, next);
        }
        applyWallCorrection(now, dt, m, ramp);
        return false;
    }

    float fuseDistance(uint32_t now, const drivers::Measurements& m, bool ramp) {
        float distance = odometry_.distance();
        if (startFront_ > 0 && m.tof[0] > 0 && m.tof[0] <= config::TOF_RELIABLE_MAX_MM &&
            fresh(now, m.tofAt[0]) && !ramp) {
            const float measured = startFront_ - m.tof[0];
            if (fabsf(measured - distance) < config::TILE_MM / 3) {
                distance = 0.7f * measured + 0.3f * distance;
            }
        }
        const bool wallL = sideWall(now, m, 3);
        const bool wallR = sideWall(now, m, 1);
        // A side wall that ends marks the tile border: it passes the side sensors when the
        // robot centre is half a tile (minus the sensor forward offset) into the move.
        const int16_t gone = int16_t(config::SIDE_WALL_THRESHOLD_MM + 40);
        const bool wallEnded = (prevWallLeft_ && !wallL && m.tof[3] > gone) ||
                               (prevWallRight_ && !wallR && m.tof[1] > gone);
        const float border = config::TILE_MM * 0.5f - config::SIDE_TOF_FORWARD_OFFSET_MM;
        if (wallEnded && fabsf(distance - border) < config::TILE_MM * 0.2f) {
            distance = 0.5f * distance + 0.5f * border;
        }
        prevWallLeft_ = wallL;
        prevWallRight_ = wallR;
        return distance;
    }

    void applyWallCorrection(uint32_t now, float dt, const drivers::Measurements& m, bool ramp) {
        const bool wallL = sideWall(now, m, 3);
        const bool wallR = sideWall(now, m, 1);
        const int16_t corridor = m.tof[1] + m.tof[3] + int16_t(config::SIDE_TOF_SPAN_MM);
        const bool corridorValid = wallL && wallR && abs(corridor - int16_t(config::TILE_MM)) < 60;
        if (corridorValid && !ramp && fabsf(m.pitch) < 2.0f &&
            fabsf(m.accelerationZ) < c_.bumpAcceleration) {
            // Between two straight walls the true heading is a right angle: pull the target
            // there slowly, biased towards the corridor centre.
            const float centerBias = centeringCorrection(m.tof[3], m.tof[1], 0.05f);
            const float targetH = normalizeAngle(nearestRightAngle(heading_) + limit(centerBias, -4.0f, 4.0f));
            heading_ = normalizeAngle(
                heading_ + limit(normalizeAngle(targetH - heading_), -0.25f, 0.25f));
        }
        float correction = pid_.update(normalizeAngle(heading_ - m.yaw), dt, c_.maxPwm / 2);
        if (wallL && wallR) {
            correction += centeringCorrection(m.tof[3], m.tof[1], c_.wallKp);
        }
        const int16_t pwm = ramp ? c_.rampPwm : c_.maxPwm;
        const WheelCommand cmd = drive(pwm, correction);
        motor_.target(cmd.left, cmd.right);
    }

    bool prerequisites(const drivers::Measurements& m, uint32_t now) {
        if (active()) {
            error_ = Failure::Busy;
            return false;
        }
        // Motion needs the measured speeds ('v' on the calibration bench) and IMU axes that
        // match config.h (gravity on the configured "up" axis).
        if (!motor_.enabled() || !c_.motionCalibrated || c_.speedMmPerSecond <= 0 ||
            m.upGravity < 4.9f) {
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
    SoftwareStallDetector stall_;
    MotionState state_{MotionState::Idle};
    MotionState afterAlign_{MotionState::Idle};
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
    float yawSnap_{};
    int16_t startFront_{-1};
    bool ramping_{};
    bool prevWallLeft_{};
    bool prevWallRight_{};
    bool yawSnapPending_{};
    uint8_t rampSign_{};
};

}  // namespace rescue::control
