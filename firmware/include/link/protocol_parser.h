#pragma once

#include <stddef.h>
#include <stdint.h>

#include "../protocol_gen.h"
#include "cobs.h"
#include "crc16.h"

namespace rescue::link {

struct Frame {
    protocol::MessageType type{};
    uint8_t flags{};
    uint8_t sequence{};
    uint16_t payloadSize{};
    uint8_t payload[protocol::MAX_PAYLOAD_SIZE]{};
};

class ProtocolParser {
public:
    bool push(uint8_t byte, Frame& frame) {
        if (byte == 0) {
            if (discarding_) { discarding_ = false; return false; }
            if (encodedSize_ == 0) {
                return false;
            }
            const size_t decodedSize = cobsDecode(encoded_, encodedSize_, packet_, sizeof(packet_));
            encodedSize_ = 0;
            if (decodedSize == 0) {
                ++errors_;
                return false;
            }
            return parsePacket(decodedSize, frame);
        }
        if (discarding_) return false;
        if (encodedSize_ >= sizeof(encoded_)) {
            encodedSize_ = 0;
            discarding_ = true;
            ++errors_;
            return false;
        }
        encoded_[encodedSize_++] = byte;
        return false;
    }

    uint32_t errors() const { return errors_; }

private:
    bool parsePacket(size_t size, Frame& frame) {
        if (size < 8 || size > protocol::MAX_PACKET_SIZE) {
            ++errors_;
            return false;
        }
        const uint16_t expected = static_cast<uint16_t>(packet_[size - 2]) |
                                  (static_cast<uint16_t>(packet_[size - 1]) << 8U);
        if (crc16Ccitt(packet_, size - 2) != expected || packet_[0] != protocol::VERSION ||
            !protocol::validMessageType(packet_[1]) || packet_[2] > 1) {
            ++errors_;
            return false;
        }
        const uint16_t payloadSize = static_cast<uint16_t>(packet_[4]) |
                                     (static_cast<uint16_t>(packet_[5]) << 8U);
        if (payloadSize > protocol::MAX_PAYLOAD_SIZE || payloadSize + 8 != size) {
            ++errors_;
            return false;
        }
        frame.type = static_cast<protocol::MessageType>(packet_[1]);
        frame.flags = packet_[2];
        frame.sequence = packet_[3];
        frame.payloadSize = payloadSize;
        for (uint16_t index = 0; index < payloadSize; ++index) {
            frame.payload[index] = packet_[6 + index];
        }
        return true;
    }

    uint8_t encoded_[protocol::MAX_PACKET_SIZE + 2]{};
    uint8_t packet_[protocol::MAX_PACKET_SIZE]{};
    size_t encodedSize_{};
    uint32_t errors_{};
    bool discarding_{};
};

}  // namespace rescue::link
