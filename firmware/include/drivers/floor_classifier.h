#pragma once

#include <stdint.h>
#include "config.h"

namespace rescue::drivers {
enum class Floor : uint8_t { Normal, Black, Silver, Blue, Red, Unknown };
struct FloorSample { uint16_t red{}, green{}, blue{}, clear{}; };
inline Floor classifyFloor(const FloorSample& sample, const config::Calibration& c) {
    // Controllare floorMinimumClear prima di floorBlackClear: letture troppo basse indicano sensore coperto/scollegato.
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
}
