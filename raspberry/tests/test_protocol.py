import pytest

from rescue.codec import (
    Frame,
    FrameParser,
    ProtocolError,
    cobs_decode,
    cobs_encode,
    crc16_ccitt,
    decode_frame,
    encode_frame,
)
from rescue.protocol_gen import MessageType


def test_crc_standard_vector():
    assert crc16_ccitt(b"123456789") == 0x29B1


@pytest.mark.parametrize("payload", [b"", b"\x00", b"\x00\x00", bytes(range(256))])
def test_cobs_round_trip(payload):
    assert cobs_decode(cobs_encode(payload)) == payload


def test_frame_fragmentation_and_concatenation():
    first = encode_frame(Frame(MessageType.PING, 7, b"\x00\x01"))
    second = encode_frame(Frame(MessageType.STOP, 8))
    parser = FrameParser()
    assert parser.feed(first[:2]) == []
    frames = parser.feed(first[2:] + second)
    assert [(frame.message_type, frame.sequence) for frame in frames] == [
        (MessageType.PING, 7),
        (MessageType.STOP, 8),
    ]


def test_crc_and_version_errors_are_rejected():
    encoded = bytearray(encode_frame(Frame(MessageType.PING, 1, b"abc")))
    encoded[2] ^= 0x10
    parser = FrameParser()
    assert parser.feed(encoded) == []
    assert parser.errors == 1


def test_payload_size_limit():
    with pytest.raises(ProtocolError):
        encode_frame(Frame(MessageType.RESTORE_CHUNK, payload=bytes(181)))


def test_generated_protocol_matches_specification():
    import importlib.util
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[2]
    module_spec = importlib.util.spec_from_file_location("generate_protocol", root / "shared" / "generate_protocol.py")
    generator = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(generator)
    specification = yaml.safe_load((root / "shared" / "protocol.yaml").read_text(encoding="utf-8"))
    generator.validate(specification)
    assert generator.generate_cpp(specification) == (root / "firmware" / "include" / "protocol_gen.h").read_text(encoding="utf-8")
    assert generator.generate_python(specification) == (root / "raspberry" / "src" / "rescue" / "protocol_gen.py").read_text(encoding="utf-8")


def test_pin_generator_requires_verified_rows_and_never_assigns_d2():
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    module_spec = importlib.util.spec_from_file_location("generate_pins", root / "shared" / "generate_pins.py")
    generator = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(generator)
    source = (root / "docs" / "hardware" / "PINOUT.md").read_text(encoding="utf-8")
    generated = generator.generate(source)
    assert generated == (root / "firmware" / "include" / "pins.h").read_text(encoding="utf-8")
    for expected in [
        "PIN_M1_PWM = 12;",
        "PIN_M1_DIR = 10;",
        "PIN_M2_PWM = 9;",
        "PIN_M2_DIR = 8;",
    ]:
        assert expected in generated
    assert "TODO_PIN_TEST = 44;" in generator.generate("| fixture | synthetic | `TODO_PIN_TEST = 44` | test only | certo |")
    assert "PIN_TEST = 12;" in generator.generate("| fixture | synthetic | `PIN_TEST = 12` | test only | certo |")
    assert "TODO_PIN_TEST = UNASSIGNED_PIN;" in generator.generate("TODO_PIN_TEST")
    for invalid in [
        "| fixture | synthetic | `TODO_PIN_TEST = 44` | test only | TODO |",
        "| fixture | synthetic | `PIN_TEST = 12` | test only | TODO |",
        "| fixture | synthetic | `PIN_TEST = 70` | test only | certo |",
        "| fixture | synthetic | `PIN_TEST` | unassigned verified | TODO |",
        "TODO_PIN_D2",
        "PIN_D2",
    ]:
        with pytest.raises(ValueError):
            generator.generate(invalid)
