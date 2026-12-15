// @file floor_classifier.h
// @brief RGBC floor classification, per-sensor hysteresis and fusion of the two floor sensors.
#pragma once

#include <stdint.h>
#include "config.h"

namespace rescue::drivers {
enum class Floor : uint8_t { Normal, Black, Silver, Blue, Red, Unknown };
struct FloorSample { uint16_t red{}, green{}, blue{}, clear{}; };
inline Floor classifyFloor(const FloorSample& sample, const config::Calibration& c) {
    // Check floorMinimumClear first: a reading this low means a covered or disconnected sensor
    // (the floor is lit by the white LED next to each sensor), not a black tile.
    if (sample.clear < c.floorMinimumClear) return Floor::Unknown;
    if (sample.clear < c.floorBlackClear) return Floor::Black;
    const uint32_t r = sample.red, g = sample.green, b = sample.blue;
    if (b * 10 > r * 16 && b * 10 > g * 13) return Floor::Blue;
    if (r * 10 > b * 16 && r * 10 > g * 13) return Floor::Red;
    const uint32_t maximum = r > g ? (r > b ? r : b) : (g > b ? g : b);
    const uint32_t minimum = r < g ? (r < b ? r : b) : (g < b ? g : b);
    if (sample.clear >= c.floorSilverClear && maximum - minimum < maximum / 4) return Floor::Silver;
    return Floor::Normal;
}
class FloorHysteresis {
public:
    Floor update(Floor reading) {
        if (reading == Floor::Black) { current_ = reading; count_ = 0; return current_; }
        if (reading != candidate_) { candidate_ = reading; count_ = 1; }
        else if (count_ < 3) ++count_;
        if (count_ >= 3) current_ = candidate_;
        return current_;
    }
private:
    Floor current_{Floor::Unknown}, candidate_{Floor::Unknown};
    uint8_t count_{};
};

// Combines the left and right floor sensors (both at the robot front, underneath).
// Black wins as soon as ONE sensor sees it (safety); red too (dangerous zone entrance).
// Blue and silver need BOTH sensors, so a tile border under one sensor is not misread.
// A dead or stale sensor is ignored and the other one decides alone.
inline Floor fuseFloor(Floor left, bool leftValid, Floor right, bool rightValid) {
    if (leftValid && left == Floor::Unknown) leftValid = false;
    if (rightValid && right == Floor::Unknown) rightValid = false;
    if (!leftValid && !rightValid) return Floor::Unknown;
    if (!leftValid) return right;
    if (!rightValid) return left;
    if (left == Floor::Black || right == Floor::Black) return Floor::Black;
    if (left == right) return left;
    if (left == Floor::Red || right == Floor::Red) return Floor::Red;
    return Floor::Normal;
}

// Bench/Pi calibration with the robot standing on a black tile: both sensors must read black,
// and anything far below the darkest black reading is treated as a dead sensor.
inline void calibrateBlackFloor(config::Calibration& c, uint16_t clearLeft, uint16_t clearRight) {
    const uint16_t darkest = clearLeft < clearRight ? clearLeft : clearRight;
    const uint16_t brightest = clearLeft > clearRight ? clearLeft : clearRight;
    c.floorBlackClear = uint16_t(brightest + 10);
    c.floorMinimumClear = darkest / 3 > 3 ? uint16_t(darkest / 3) : uint16_t(3);
}

// Robot standing on the silver checkpoint: keep 10 % margin below the dimmer sensor.
inline void calibrateSilverFloor(config::Calibration& c, uint16_t clearLeft, uint16_t clearRight) {
    const uint16_t dimmer = clearLeft < clearRight ? clearLeft : clearRight;
    c.floorSilverClear = uint16_t(uint32_t(dimmer) * 9 / 10);
}
}
