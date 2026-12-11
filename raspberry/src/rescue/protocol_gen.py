from enum import IntEnum

PROTOCOL_VERSION = 2
MAX_PACKET_SIZE = 192
MAX_PAYLOAD_SIZE = 180
ACK_TIMEOUT_S = 250 / 1000
MAX_RETRIES = 4
HEARTBEAT_INTERVAL_S = 250 / 1000
HEARTBEAT_TIMEOUT_S = 1000 / 1000


class MessageType(IntEnum):
    PING = 0x01
    RESTORE_BEGIN = 0x02
    RESTORE_CHUNK = 0x03
    RESTORE_END = 0x04
    MOVE_TILE = 0x05
    TURN = 0x06
    STOP = 0x07
    DEPLOY_KIT = 0x08
    LED = 0x09
    CALIBRATE = 0x0A
    CONFIG_SET = 0x0B
    HEARTBEAT = 0x0C
    BOOT = 0x81
    BUTTON_PRESSED = 0x82
    TELEMETRY = 0x83
    EVENT = 0x84
    CMD_DONE = 0x85
    CMD_FAIL = 0x86
    ACK = 0x87
    LOG = 0x88
    READY = 0x89
    HEARTBEAT_ACK = 0x8A

PAYLOAD_FORMATS = {
    MessageType.PING: '<',
    MessageType.RESTORE_BEGIN: '<III',
    MessageType.RESTORE_CHUNK: '<II',
    MessageType.RESTORE_END: '<II',
    MessageType.MOVE_TILE: '<Bhhh',
    MessageType.TURN: '<h',
    MessageType.STOP: '<',
    MessageType.DEPLOY_KIT: '<BB',
    MessageType.LED: '<B',
    MessageType.CALIBRATE: '<B',
    MessageType.CONFIG_SET: '<BB',
    MessageType.HEARTBEAT: '<',
    MessageType.BOOT: '<BHI',
    MessageType.BUTTON_PRESSED: '<',
    MessageType.TELEMETRY: '<4hhhhBHBHBBBB4H',
    MessageType.EVENT: '<BB',
    MessageType.CMD_DONE: '<B',
    MessageType.CMD_FAIL: '<BB',
    MessageType.ACK: '<B',
    MessageType.LOG: '<',
    MessageType.READY: '<',
    MessageType.HEARTBEAT_ACK: '<',
}
RESTORE_HEADER_FORMAT = '<4sHHBBhhhHH'
