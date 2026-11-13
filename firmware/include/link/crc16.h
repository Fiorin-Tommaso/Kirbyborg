#pragma once

#include <stddef.h>
#include <stdint.h>

namespace rescue::link {

inline uint16_t crc16Ccitt(const uint8_t* data, size_t size, uint16_t crc = 0xFFFF) {
    for (size_t index = 0; index < size; ++index) {
        crc ^= static_cast<uint16_t>(data[index]) << 8;
        for (uint8_t bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x8000U) ? static_cast<uint16_t>((crc << 1U) ^ 0x1021U)
                                  : static_cast<uint16_t>(crc << 1U);
        }
    }
    return crc;
}

}  // namespace rescue::link
