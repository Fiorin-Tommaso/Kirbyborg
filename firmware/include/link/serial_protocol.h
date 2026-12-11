// @file serial_protocol.h
// @brief Non-blocking COBS/CRC16 serial transport with reliable ACK/retry queue.
#pragma once

#include <Arduino.h>
#include "map_mirror.h"
#include "protocol_parser.h"

namespace rescue::link {

class SerialProtocol {
public:
    bool read(Frame& frame) {
        uint8_t budget = 64;
        while (Serial.available() && budget--) {
            if (parser_.push(Serial.read(), frame)) {
                return true;
            }
        }
        return false;
    }

    bool send(protocol::MessageType type, const uint8_t* data = nullptr, uint16_t size = 0) {
        const bool reliable = type == protocol::MessageType::MSG_BOOT ||
                              type == protocol::MessageType::MSG_BUTTON_PRESSED ||
                              type == protocol::MessageType::MSG_EVENT ||
                              type == protocol::MessageType::MSG_CMD_DONE ||
                              type == protocol::MessageType::MSG_CMD_FAIL ||
                              type == protocol::MessageType::MSG_READY;
        if (size > protocol::MAX_PAYLOAD_SIZE || queued_ == QUEUE_SIZE) {
            if (reliable) {
                fault_ = true;
            }
            return false;
        }
        auto& packet = queue_[(head_ + queued_) % QUEUE_SIZE];
        packet.type = type;
        packet.sequence = ++sequence_;
        packet.flags = reliable ? 1 : 0;
        packet.payloadSize = size;
        if (size) {
            memcpy(packet.payload, data, size);
        }
        ++queued_;
        return true;
    }

    void acknowledge(uint8_t sequence) {
        if (waiting_ && queued_ && queue_[head_].sequence == sequence) {
            waiting_ = false;
            pop();
        }
    }

    bool fault() const { return fault_; }

    void tick() {
        const uint32_t now = millis();
        if (!txSize_) {
            if (!queued_) {
                return;
            }
            if (waiting_ && now - sentAt_ < protocol::ACK_TIMEOUT_MS) {
                return;
            }
            if (waiting_ && ++retries_ > protocol::MAX_RETRIES) {
                fault_ = true;
                waiting_ = false;
                pop();
                return;
            }
            auto& frame = queue_[head_];
            uint8_t packet[protocol::MAX_PACKET_SIZE];
            packet[0] = protocol::VERSION;
            packet[1] = uint8_t(frame.type);
            packet[2] = frame.flags;
            packet[3] = frame.sequence;
            write16(packet + 4, frame.payloadSize);
            memcpy(packet + 6, frame.payload, frame.payloadSize);
            const uint16_t crc = crc16Ccitt(packet, 6 + frame.payloadSize);
            write16(packet + 6 + frame.payloadSize, crc);
            txSize_ = cobsEncode(packet, frame.payloadSize + 8, tx_, sizeof(tx_) - 1);
            tx_[txSize_++] = 0;
            txOffset_ = 0;
            if (frame.flags) {
                if (!waiting_) {
                    retries_ = 0;
                }
                waiting_ = true;
                sentAt_ = now;
            } else {
                pop();
            }
        }
        const size_t available = Serial.availableForWrite();
        const size_t remaining = txSize_ - txOffset_;
        const size_t count = available < remaining ? available : remaining;
        if (count) {
            Serial.write(tx_ + txOffset_, count);
            txOffset_ += count;
        }
        if (txOffset_ == txSize_) {
            txSize_ = 0;
        }
    }

    void ack(uint8_t sequence) { send(protocol::MessageType::MSG_ACK, &sequence, 1); }

    void done(uint8_t sequence) {
        resultSequence_ = sequence;
        resultReason_ = 0;
        resultType_ = protocol::MessageType::MSG_CMD_DONE;
        send(resultType_, &sequence, 1);
    }

    void fail(uint8_t sequence, uint8_t reason) {
        resultSequence_ = sequence;
        resultReason_ = reason;
        resultType_ = protocol::MessageType::MSG_CMD_FAIL;
        const uint8_t p[] = {sequence, reason};
        send(resultType_, p, 2);
    }

    void replay(uint8_t sequence) {
        if (resultSequence_ == sequence) {
            const uint8_t p[] = {sequence, resultReason_};
            const uint16_t len = resultType_ == protocol::MessageType::MSG_CMD_DONE ? 1 : 2;
            send(resultType_, p, len);
        }
    }

    void log(const char* text) {
        const size_t size = strnlen(text, 100);
        send(protocol::MessageType::MSG_LOG, reinterpret_cast<const uint8_t*>(text), size);
    }

private:
    void pop() {
        head_ = (head_ + 1) % QUEUE_SIZE;
        --queued_;
    }

    static constexpr uint8_t QUEUE_SIZE = 6;
    ProtocolParser parser_;
    Frame queue_[QUEUE_SIZE]{};
    uint8_t head_{};
    uint8_t queued_{};
    uint8_t sequence_{};
    uint8_t tx_[protocol::MAX_PACKET_SIZE + 3]{};
    size_t txSize_{};
    size_t txOffset_{};
    bool waiting_{};
    bool fault_{};
    uint8_t retries_{};
    uint8_t resultSequence_{};
    uint8_t resultReason_{};
    uint32_t sentAt_{};
    protocol::MessageType resultType_{};
};

}  // namespace rescue::link
