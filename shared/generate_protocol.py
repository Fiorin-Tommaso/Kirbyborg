#!/usr/bin/env python3
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "shared" / "protocol.yaml"


def validate(spec):
    ids = [entry["id"] for entry in spec["messages"].values()]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate message id")
    if not 0 < spec["max_payload_size"] <= spec["max_packet_size"] - 8:
        raise ValueError("Invalid packet/payload size")


def generate_cpp(spec):
    lines = [
        "#pragma once",
        "",
        "#include <stdint.h>",
        "#include <stddef.h>",
        "",
        "namespace rescue::protocol {",
        f"constexpr uint8_t VERSION = {spec['version']};",
        f"constexpr size_t MAX_PACKET_SIZE = {spec['max_packet_size']};",
        f"constexpr size_t MAX_PAYLOAD_SIZE = {spec['max_payload_size']};",
        f"constexpr uint16_t ACK_TIMEOUT_MS = {spec['ack_timeout_ms']};",
        f"constexpr uint8_t MAX_RETRIES = {spec['max_retries']};",
        f"constexpr uint16_t HEARTBEAT_INTERVAL_MS = {spec['heartbeat_interval_ms']};",
        f"constexpr uint16_t HEARTBEAT_TIMEOUT_MS = {spec['heartbeat_timeout_ms']};",
        "",
        "enum class MessageType : uint8_t {",
    ]
    lines.extend(f"    MSG_{name} = 0x{entry['id']:02X}," for name, entry in spec["messages"].items())
    lines.extend(["};", "", "constexpr bool validMessageType(uint8_t type) {", "    switch (type) {"])
    lines.extend(f"        case 0x{entry['id']:02X}:" for entry in spec["messages"].values())
    lines.extend(["            return true;", "        default: return false;", "    }", "}", "", "}  // namespace rescue::protocol", ""])
    return "\n".join(lines)


def generate_python(spec):
    lines = [
        "from enum import IntEnum",
        "",
        f"PROTOCOL_VERSION = {spec['version']}",
        f"MAX_PACKET_SIZE = {spec['max_packet_size']}",
        f"MAX_PAYLOAD_SIZE = {spec['max_payload_size']}",
        f"ACK_TIMEOUT_S = {spec['ack_timeout_ms']} / 1000",
        f"MAX_RETRIES = {spec['max_retries']}",
        f"HEARTBEAT_INTERVAL_S = {spec['heartbeat_interval_ms']} / 1000",
        f"HEARTBEAT_TIMEOUT_S = {spec['heartbeat_timeout_ms']} / 1000",
        "",
        "",
        "class MessageType(IntEnum):",
    ]
    lines.extend(f"    {name} = 0x{entry['id']:02X}" for name, entry in spec["messages"].items())
    lines.extend(["", "PAYLOAD_FORMATS = {"])
    lines.extend(f"    MessageType.{name}: {entry['format']!r}," for name, entry in spec["messages"].items())
    lines.extend(["}", f"RESTORE_HEADER_FORMAT = {spec['restore']['header_format']!r}", ""])
    return "\n".join(lines)


def main():
    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    validate(spec)
    outputs = {
        ROOT / "firmware" / "include" / "protocol_gen.h": generate_cpp(spec),
        ROOT / "raspberry" / "src" / "rescue" / "protocol_gen.py": generate_python(spec),
    }
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as output:
            output.write(content)
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
