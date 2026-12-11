#pragma once

#include <stdint.h>
#include <stddef.h>

namespace rescue::protocol {
constexpr uint8_t VERSION = 2;
constexpr size_t MAX_PACKET_SIZE = 192;
constexpr size_t MAX_PAYLOAD_SIZE = 180;
constexpr uint16_t ACK_TIMEOUT_MS = 250;
constexpr uint8_t MAX_RETRIES = 4;
constexpr uint16_t HEARTBEAT_INTERVAL_MS = 250;
constexpr uint16_t HEARTBEAT_TIMEOUT_MS = 1000;

enum class MessageType : uint8_t {
    MSG_PING = 0x01,
    MSG_RESTORE_BEGIN = 0x02,
    MSG_RESTORE_CHUNK = 0x03,
    MSG_RESTORE_END = 0x04,
    MSG_MOVE_TILE = 0x05,
    MSG_TURN = 0x06,
    MSG_STOP = 0x07,
    MSG_DEPLOY_KIT = 0x08,
    MSG_LED = 0x09,
    MSG_CALIBRATE = 0x0A,
    MSG_CONFIG_SET = 0x0B,
    MSG_HEARTBEAT = 0x0C,
    MSG_BOOT = 0x81,
    MSG_BUTTON_PRESSED = 0x82,
    MSG_TELEMETRY = 0x83,
    MSG_EVENT = 0x84,
    MSG_CMD_DONE = 0x85,
    MSG_CMD_FAIL = 0x86,
    MSG_ACK = 0x87,
    MSG_LOG = 0x88,
    MSG_READY = 0x89,
    MSG_HEARTBEAT_ACK = 0x8A,
};

constexpr bool validMessageType(uint8_t type) {
    switch (type) {
        case 0x01:
        case 0x02:
        case 0x03:
        case 0x04:
        case 0x05:
        case 0x06:
        case 0x07:
        case 0x08:
        case 0x09:
        case 0x0A:
        case 0x0B:
        case 0x0C:
        case 0x81:
        case 0x82:
        case 0x83:
        case 0x84:
        case 0x85:
        case 0x86:
        case 0x87:
        case 0x88:
        case 0x89:
        case 0x8A:
            return true;
        default: return false;
    }
}

}  // namespace rescue::protocol
