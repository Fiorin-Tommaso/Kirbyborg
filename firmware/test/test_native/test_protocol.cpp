#include <cstring>
#include <unity.h>

#include "link/cobs.h"
#include "link/crc16.h"
#include "link/protocol_parser.h"
#include "link/map_mirror.h"
#include "drivers/floor_classifier.h"
#include "behaviors/blue_guard.h"
#include "control/pid.h"

using namespace rescue::link;
using rescue::protocol::MessageType;

void setUp() {}
void tearDown() {}

void test_crc_vector() {
    const auto* text = reinterpret_cast<const uint8_t*>("123456789");
    TEST_ASSERT_EQUAL_HEX16(0x29B1, crc16Ccitt(text, 9));
}

void test_cobs_round_trip_with_zeroes() {
    const uint8_t input[] = {0x11, 0x00, 0x22, 0x00, 0x00, 0x33};
    uint8_t encoded[32]{};
    uint8_t decoded[32]{};
    const size_t encodedSize = cobsEncode(input, sizeof(input), encoded, sizeof(encoded));
    TEST_ASSERT_GREATER_THAN(0, encodedSize);
    const size_t decodedSize = cobsDecode(encoded, encodedSize, decoded, sizeof(decoded));
    TEST_ASSERT_EQUAL(sizeof(input), decodedSize);
    TEST_ASSERT_EQUAL_UINT8_ARRAY(input, decoded, sizeof(input));
}

size_t makeFrame(uint8_t sequence, uint8_t value, uint8_t* output, size_t capacity) {
    uint8_t packet[16] = {rescue::protocol::VERSION, static_cast<uint8_t>(MessageType::MSG_PING), 0,
                          sequence, 1, 0, value, 0};
    const uint16_t crc = crc16Ccitt(packet, 7);
    packet[7] = crc & 0xFF;
    packet[8] = crc >> 8U;
    const size_t size = cobsEncode(packet, 9, output, capacity);
    output[size] = 0;
    return size + 1;
}

void test_parser_fragmented_and_corrupt_frames() {
    ProtocolParser parser;
    Frame frame{};
    uint8_t encoded[32]{};
    const size_t size = makeFrame(7, 42, encoded, sizeof(encoded));
    bool received = false;
    for (size_t index = 0; index < size; ++index) {
        received = parser.push(encoded[index], frame) || received;
    }
    TEST_ASSERT_TRUE(received);
    TEST_ASSERT_EQUAL_UINT8(7, frame.sequence);
    TEST_ASSERT_EQUAL_UINT8(42, frame.payload[0]);

    encoded[2] ^= 0x40;
    received = false;
    for (size_t index = 0; index < size; ++index) {
        received = parser.push(encoded[index], frame) || received;
    }
    TEST_ASSERT_FALSE(received);
    TEST_ASSERT_EQUAL(1, parser.errors());
}

void test_parser_overflow_discard() {
    ProtocolParser parser; Frame frame; uint8_t encoded[32];
    for (int i = 0; i < 200; ++i) TEST_ASSERT_FALSE(parser.push(1, frame));
    const size_t size = makeFrame(1, 3, encoded, sizeof(encoded));
    for (size_t i = 0; i < size; ++i) TEST_ASSERT_FALSE(parser.push(encoded[i], frame));
    bool received = false;
    for (size_t i = 0; i < size; ++i) received |= parser.push(encoded[i], frame);
    TEST_ASSERT_TRUE(received);
    TEST_ASSERT_EQUAL(1, parser.errors());
}

void test_mirror_atomic_crc_and_black_guard() {
    uint8_t stream[23] = {'R', 'S', 'M', '1', 3, 0, 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 8, 0, 1, 0, 0x08, '{', '}'};
    uint32_t crc = 0xFFFFFFFFUL;
    for (auto byte : stream) crc = crc32Update(crc, byte);
    crc ^= 0xFFFFFFFFUL;
    MapMirror mirror;
    TEST_ASSERT_TRUE(mirror.begin(sizeof(stream), crc));
    TEST_ASSERT_FALSE(mirror.ready());
    TEST_ASSERT_FALSE(mirror.chunk(1, stream, 10));
    TEST_ASSERT_TRUE(mirror.chunk(0, stream, 10));
    TEST_ASSERT_TRUE(mirror.chunk(10, stream + 10, sizeof(stream) - 10));
    TEST_ASSERT_TRUE(mirror.end(crc));
    TEST_ASSERT_TRUE(mirror.ready());
    TEST_ASSERT_FALSE(mirror.canMove());
    TEST_ASSERT_TRUE(mirror.setHeading(3));
    TEST_ASSERT_FALSE(mirror.canMove());
    TEST_ASSERT_TRUE(mirror.begin(sizeof(stream), crc));
    stream[22] ^= 1;
    TEST_ASSERT_TRUE(mirror.chunk(0, stream, sizeof(stream)));
    TEST_ASSERT_FALSE(mirror.end(crc));
    TEST_ASSERT_FALSE(mirror.ready());
    TEST_ASSERT_FALSE(mirror.begin(60001, crc));
}

void test_floor_hysteresis_and_classes() {
    rescue::config::Calibration c;
    using namespace rescue::drivers;
    TEST_ASSERT_EQUAL(Floor::Black, classifyFloor({1, 1, 1, 1}, c));
    TEST_ASSERT_EQUAL(Floor::Blue, classifyFloor({10, 10, 100, 200}, c));
    TEST_ASSERT_EQUAL(Floor::Red, classifyFloor({100, 10, 10, 200}, c));
    TEST_ASSERT_EQUAL(Floor::Silver, classifyFloor({300, 300, 300, 1800}, c));
    FloorHysteresis hysteresis;
    TEST_ASSERT_EQUAL(Floor::Unknown, hysteresis.update(Floor::Normal));
    hysteresis.update(Floor::Normal);
    TEST_ASSERT_EQUAL(Floor::Normal, hysteresis.update(Floor::Normal));
    TEST_ASSERT_EQUAL(Floor::Black, hysteresis.update(Floor::Black));
}

void test_blue_guard_stop_and_wraparound() {
    rescue::behaviors::BlueGuard guard;
    guard.observe(true, true, 0xFFFFFF00UL);
    TEST_ASSERT_FALSE(guard.permitsMovement());
    guard.observe(true, true, uint32_t(0xFFFFFF00UL + 5000UL));
    TEST_ASSERT_FALSE(guard.permitsMovement());
    guard.observe(true, true, uint32_t(0xFFFFFF00UL + 5200UL));
    TEST_ASSERT_TRUE(guard.permitsMovement());
    guard.observe(true, false, 6000);
    TEST_ASSERT_FALSE(guard.permitsMovement());
    guard.observe(false, true, 7000);
    TEST_ASSERT_TRUE(guard.permitsMovement());
}

void test_pid_angle_and_limits() {
    using namespace rescue::control;
    TEST_ASSERT_FLOAT_WITHIN(0.001, -179, normalizeAngle(181));
    Pid pid(2, 1, 0);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 20, pid.update(100, 0.01, 20));
    pid.reset();
    TEST_ASSERT_FLOAT_WITHIN(0.001, 0, pid.update(0, 0.01, 20));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_crc_vector);
    RUN_TEST(test_cobs_round_trip_with_zeroes);
    RUN_TEST(test_parser_fragmented_and_corrupt_frames);
    RUN_TEST(test_parser_overflow_discard);
    RUN_TEST(test_mirror_atomic_crc_and_black_guard);
    RUN_TEST(test_floor_hysteresis_and_classes);
    RUN_TEST(test_blue_guard_stop_and_wraparound);
    RUN_TEST(test_pid_angle_and_limits);
    return UNITY_END();
}
