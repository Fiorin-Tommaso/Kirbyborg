#pragma once

#include <stdint.h>
#include "config.h"

namespace rescue::behaviors {
class BlueGuard {
public:
    void observe(bool blue, bool stopped, uint32_t now) {
        if (!blue) { onBlue_ = waiting_ = false; return; }
        if (!onBlue_) { onBlue_ = waiting_ = true; since_ = now; }
        if (!stopped) { waiting_ = true; since_ = now; }
        if (waiting_ && stopped && uint32_t(now - since_) >= config::BLUE_WAIT_MS) waiting_ = false;
    }
    bool permitsMovement() const { return !waiting_; }
private:
    bool onBlue_{}, waiting_{};
    uint32_t since_{};
};
}
