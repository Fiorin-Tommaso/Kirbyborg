// @file map_mirror.h
// @brief Compact 2-bit/cell safety mirror on Mega SRAM with CRC32 atomic restore.
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "config.h"

namespace rescue::link {

inline uint32_t crc32Update(uint32_t crc, uint8_t byte) {
    crc ^= byte;
    for (uint8_t bit = 0; bit < 8; ++bit) {
        crc = (crc >> 1) ^ (0xEDB88320UL & (0UL - (crc & 1)));
    }
    return crc;
}

inline uint16_t read16(const uint8_t* p) {
    return uint16_t(p[0]) | (uint16_t(p[1]) << 8);
}

inline uint32_t read32(const uint8_t* p) {
    return uint32_t(read16(p)) | (uint32_t(read16(p + 2)) << 16);
}

inline void write16(uint8_t* p, uint16_t value) {
    p[0] = value & 255;
    p[1] = value >> 8;
}

class MapMirror {
public:
    bool begin(uint32_t size, uint32_t checksum) {
        ready_ = false;
        receiving_ = size >= HEADER_SIZE && size <= config::RESTORE_MAX_STREAM_BYTES;
        expectedSize_ = size;
        expectedCrc_ = checksum;
        received_ = 0;
        crc_ = 0xFFFFFFFFUL;
        memset(staging_, 0, sizeof(staging_));
        return receiving_;
    }

    bool chunk(uint32_t offset, const uint8_t* data, size_t size) {
        if (!receiving_ || offset != received_ || size > expectedSize_ - received_) {
            return false;
        }
        for (size_t i = 0; i < size; ++i) {
            const uint32_t position = received_++;
            crc_ = crc32Update(crc_, data[i]);
            if (position < HEADER_SIZE) {
                header_[position] = data[i];
            }
            if (position == HEADER_SIZE - 1 && !validateHeader()) {
                receiving_ = false;
                return false;
            }
            if (position >= HEADER_SIZE && position < HEADER_SIZE + stagingLength_) {
                staging_[position - HEADER_SIZE] = data[i];
            }
        }
        return true;
    }

    bool end(uint32_t checksum) {
        receiving_ = false;
        const bool valid = received_ == expectedSize_ && checksum == expectedCrc_ &&
                           (crc_ ^ 0xFFFFFFFFUL) == checksum && validateHeader();
        if (!valid) {
            return false;
        }
        width_ = read16(header_ + 4);
        height_ = read16(header_ + 6);
        levels_ = header_[8];
        heading_ = header_[9];
        x_ = int16_t(read16(header_ + 10));
        y_ = int16_t(read16(header_ + 12));
        z_ = int16_t(read16(header_ + 14));
        kits_ = read16(header_ + 16);
        destinationZ_ = z_;
        memcpy(active_, staging_, stagingLength_);
        ready_ = true;
        return true;
    }

    bool setHeading(uint8_t heading) {
        if (!ready_ || heading > 3) {
            return false;
        }
        heading_ = heading;
        return true;
    }

    bool setDestination(int16_t x, int16_t y, int16_t z) {
        int16_t expectedX = x_;
        int16_t expectedY = y_;
        neighbor(expectedX, expectedY, heading_);
        const bool valid = ready_ && heading_ <= 3 && x == expectedX && y == expectedY &&
                           validPosition(x, y, z) && z >= z_ - 1 && z <= z_ + 1;
        if (!valid) {
            return false;
        }
        destinationZ_ = z;
        return true;
    }

    void levelChanged(int8_t delta) {
        if (z_ + delta >= 0 && z_ + delta < levels_) {
            destinationZ_ = z_ + delta;
        }
    }

    bool canMove() const {
        if (!ready_ || heading_ > 3) {
            return false;
        }
        int16_t x = x_;
        int16_t y = y_;
        neighbor(x, y, heading_);
        return validPosition(x, y, destinationZ_) && tile(x, y, destinationZ_) != 2;
    }

    void moved() {
        neighbor(x_, y_, heading_);
        z_ = destinationZ_;
    }

    void turned(int16_t degrees) { heading_ = (heading_ + degrees / 90 + 4) % 4; }
    bool ready() const { return ready_; }
    uint8_t heading() const { return heading_; }
    uint16_t kits() const { return kits_; }
    void consumedKit() { if (kits_) --kits_; }
    int16_t x() const { return x_; }
    int16_t y() const { return y_; }
    int16_t z() const { return z_; }

private:
    static constexpr uint8_t HEADER_SIZE = 20;

    bool validateHeader() {
        if (memcmp(header_, "RSM1", 4) != 0) {
            return false;
        }
        const uint32_t width = read16(header_ + 4);
        const uint32_t height = read16(header_ + 6);
        const uint32_t levels = header_[8];
        const uint32_t cells = width * height * levels;
        stagingLength_ = read16(header_ + 18);
        const int16_t x = int16_t(read16(header_ + 10));
        const int16_t y = int16_t(read16(header_ + 12));
        const int16_t z = int16_t(read16(header_ + 14));
        return width && height && levels &&
               cells <= uint32_t(config::MIRROR_CAPACITY) * 4 &&
               stagingLength_ == (cells + 3) / 4 &&
               HEADER_SIZE + stagingLength_ <= expectedSize_ &&
               x >= 0 && y >= 0 && z >= 0 &&
               x < int32_t(width) && y < int32_t(height) && z < int32_t(levels) &&
               (header_[9] < 4 || header_[9] == 255);
    }

    bool validPosition(int16_t x, int16_t y, int16_t z) const {
        return x >= 0 && y >= 0 && z >= 0 &&
               uint16_t(x) < width_ && uint16_t(y) < height_ && z < levels_;
    }

    uint8_t tile(int16_t x, int16_t y, int16_t z) const {
        const uint32_t index = (uint32_t(z) * height_ + y) * width_ + x;
        return (active_[index / 4] >> (2 * (index % 4))) & 3;
    }

    static void neighbor(int16_t& x, int16_t& y, uint8_t heading) {
        if (heading == 0) --y;
        else if (heading == 1) ++x;
        else if (heading == 2) ++y;
        else if (heading == 3) --x;
    }

    uint8_t active_[config::MIRROR_CAPACITY]{};
    uint8_t staging_[config::MIRROR_CAPACITY]{};
    uint8_t header_[HEADER_SIZE]{};
    uint32_t expectedSize_{};
    uint32_t expectedCrc_{};
    uint32_t received_{};
    uint32_t crc_{};
    uint16_t width_{};
    uint16_t height_{};
    uint16_t stagingLength_{};
    uint16_t kits_{};
    int16_t x_{};
    int16_t y_{};
    int16_t z_{};
    int16_t destinationZ_{};
    uint8_t levels_{};
    uint8_t heading_{255};
    bool ready_{};
    bool receiving_{};
};

}  // namespace rescue::link
