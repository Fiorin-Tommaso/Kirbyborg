"""COBS framing, CRC16-CCITT-FALSE verification, and incremental packet parser."""
from __future__ import annotations

from dataclasses import dataclass

from .protocol_gen import MAX_PACKET_SIZE, MAX_PAYLOAD_SIZE, PROTOCOL_VERSION, MessageType

HEADER_SIZE = 6
CRC_SIZE = 2


class ProtocolError(ValueError):
    pass


def crc16_ccitt(data: bytes, initial: int = 0xFFFF) -> int:
    crc = initial
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def cobs_encode(data: bytes) -> bytes:
    output = bytearray([0])
    code_index = 0
    code = 1
    for byte in data:
        if byte == 0:
            output[code_index] = code
            code_index = len(output)
            output.append(0)
            code = 1
        else:
            output.append(byte)
            code += 1
            if code == 0xFF:
                output[code_index] = code
                code_index = len(output)
                output.append(0)
                code = 1
    output[code_index] = code
    return bytes(output)


def cobs_decode(data: bytes) -> bytes:
    if not data or 0 in data:
        raise ProtocolError("Invalid COBS frame")
    output = bytearray()
    index = 0
    while index < len(data):
        code = data[index]
        if code == 0 or index + code > len(data):
            raise ProtocolError("Invalid COBS code")
        index += 1
        output.extend(data[index:index + code - 1])
        index += code - 1
        if code != 0xFF and index < len(data):
            output.append(0)
    return bytes(output)


@dataclass(frozen=True)
class Frame:
    message_type: MessageType
    sequence: int = 0
    payload: bytes = b""
    flags: int = 0


def encode_packet(frame: Frame) -> bytes:
    if len(frame.payload) > MAX_PAYLOAD_SIZE:
        raise ProtocolError("Payload too large")
    message_type = MessageType(frame.message_type)
    packet = bytearray((PROTOCOL_VERSION, message_type, frame.flags, frame.sequence & 0xFF))
    packet.extend(len(frame.payload).to_bytes(2, "little"))
    packet.extend(frame.payload)
    packet.extend(crc16_ccitt(packet).to_bytes(2, "little"))
    if len(packet) > MAX_PACKET_SIZE:
        raise ProtocolError("Packet too large")
    return bytes(packet)


def decode_packet(packet: bytes) -> Frame:
    if len(packet) < HEADER_SIZE + CRC_SIZE or len(packet) > MAX_PACKET_SIZE:
        raise ProtocolError("Invalid packet size")
    if packet[-2:] != crc16_ccitt(packet[:-2]).to_bytes(2, "little"):
        raise ProtocolError("CRC mismatch")
    if packet[0] != PROTOCOL_VERSION:
        raise ProtocolError("Protocol version mismatch")
    if packet[2] > 1:
        raise ProtocolError("Unsupported frame flags")
    payload_size = int.from_bytes(packet[4:6], "little")
    if payload_size != len(packet) - HEADER_SIZE - CRC_SIZE:
        raise ProtocolError("Payload length mismatch")
    try:
        message_type = MessageType(packet[1])
    except ValueError as error:
        raise ProtocolError("Unknown message type") from error
    return Frame(message_type, packet[3], packet[6:-2], packet[2])


def encode_frame(frame: Frame) -> bytes:
    return cobs_encode(encode_packet(frame)) + b"\x00"


def decode_frame(encoded: bytes) -> Frame:
    if encoded.endswith(b"\x00"):
        encoded = encoded[:-1]
    return decode_packet(cobs_decode(encoded))


class FrameParser:
    def __init__(self):
        self._buffer = bytearray()
        self._discarding = False
        self.errors = 0

    def feed(self, data: bytes) -> list[Frame]:
        frames = []
        for byte in data:
            if byte == 0:
                if self._discarding:
                    self._discarding = False
                    continue
                if self._buffer:
                    try:
                        frames.append(decode_frame(bytes(self._buffer)))
                    except ProtocolError:
                        self.errors += 1
                    self._buffer.clear()
                continue
            if self._discarding:
                continue
            self._buffer.append(byte)
            if len(self._buffer) > MAX_PACKET_SIZE + 2:
                self._buffer.clear()
                self._discarding = True
                self.errors += 1
        return frames
