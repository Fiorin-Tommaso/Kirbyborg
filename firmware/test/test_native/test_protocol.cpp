#include <cstring>
#include <unity.h>

#include "link/cobs.h"
#include "link/crc16.h"
#include "link/protocol_parser.h"
#include "link/map_mirror.h"
#include "drivers/floor_classifier.h"
#include "behaviors/blue_guard.h"
#include "control/pid.h"
#include "control/drive_mix.h"
#include "control/imu_frame.h"
#include "control/stall_detector.h"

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
    TEST_ASSERT_EQUAL(Floor::Unknown, classifyFloor({1, 1, 1, 1}, c));   // dead sensor
    TEST_ASSERT_EQUAL(Floor::Black, classifyFloor({30, 30, 30, 30}, c));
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

void test_floor_fusion_two_sensors() {
    using namespace rescue::drivers;
    TEST_ASSERT_EQUAL(Floor::Black, fuseFloor(Floor::Black, true, Floor::Normal, true));
    TEST_ASSERT_EQUAL(Floor::Black, fuseFloor(Floor::Normal, true, Floor::Black, true));
    TEST_ASSERT_EQUAL(Floor::Normal, fuseFloor(Floor::Blue, true, Floor::Normal, true));
    TEST_ASSERT_EQUAL(Floor::Blue, fuseFloor(Floor::Blue, true, Floor::Blue, true));
    TEST_ASSERT_EQUAL(Floor::Normal, fuseFloor(Floor::Silver, true, Floor::Normal, true));
    TEST_ASSERT_EQUAL(Floor::Red, fuseFloor(Floor::Red, true, Floor::Normal, true));
    TEST_ASSERT_EQUAL(Floor::Blue, fuseFloor(Floor::Unknown, true, Floor::Blue, true));
    TEST_ASSERT_EQUAL(Floor::Silver, fuseFloor(Floor::Normal, false, Floor::Silver, true));
    TEST_ASSERT_EQUAL(Floor::Unknown, fuseFloor(Floor::Normal, false, Floor::Black, false));
}

void test_floor_calibration_helpers() {
    rescue::config::Calibration c;
    rescue::drivers::calibrateBlackFloor(c, 60, 90);
    TEST_ASSERT_EQUAL_UINT16(100, c.floorBlackClear);
    TEST_ASSERT_EQUAL_UINT16(20, c.floorMinimumClear);
    rescue::drivers::calibrateSilverFloor(c, 2000, 1800);
    TEST_ASSERT_EQUAL_UINT16(1620, c.floorSilverClear);
    using rescue::drivers::Floor;
    TEST_ASSERT_EQUAL(Floor::Black, rescue::drivers::classifyFloor({70, 70, 70, 80}, c));
    TEST_ASSERT_EQUAL(Floor::Unknown, rescue::drivers::classifyFloor({5, 5, 5, 10}, c));
}

void test_imu_frame_mapping() {
    using namespace rescue::control;
    TEST_ASSERT_EQUAL_INT8(2, leftAxis(3, 1));    // z up, x forward -> y left
    TEST_ASSERT_EQUAL_INT8(-2, leftAxis(3, -1));  // x backward -> y right, left = -y
    TEST_ASSERT_EQUAL_INT8(-1, leftAxis(2, -3));  // board standing: y up, -z forward -> -x left
    TEST_ASSERT_TRUE(validImuFrame(3, 1));
    TEST_ASSERT_FALSE(validImuFrame(3, -3));
    // Chip flat (z up, x forward): gyro +z is counter-clockwise -> negative clockwise yaw rate.
    BodyVector g = toBody(3, 1, 0, 0, 10);
    TEST_ASSERT_FLOAT_WITHIN(0.001, -10, yawRateClockwise(g));
    // Nose up: accelerometer sees gravity partly on +forward.
    BodyVector a = toBody(3, 1, 4.9f, 0, 8.5f);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 4.9f, a.forward);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 8.5f, a.up);
    // Same robot with the chip mounted backwards (x pointing to the rear).
    BodyVector back = toBody(3, -1, -4.9f, 0, 8.5f);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 4.9f, back.forward);
    TEST_ASSERT_EQUAL_INT8(-3, dominantAxis(0.1f, 0.2f, -9.8f));
}

void test_drive_mix_signs() {
    using namespace rescue::control;
    WheelCommand cw = spin(50);
    TEST_ASSERT_EQUAL_INT16(50, cw.left);
    TEST_ASSERT_EQUAL_INT16(-50, cw.right);
    WheelCommand steer = drive(100, 10);  // positive correction = clockwise
    TEST_ASSERT_GREATER_THAN(steer.right, steer.left);
    // Farther from the left wall -> steer counter-clockwise (negative correction).
    TEST_ASSERT_TRUE(centeringCorrection(120, 40, 0.1f) < 0);
    TEST_ASSERT_EQUAL_INT16(35, withDeadband(5, 35));
    TEST_ASSERT_EQUAL_INT16(-35, withDeadband(-5, 35));
    TEST_ASSERT_EQUAL_INT16(0, withDeadband(0, 35));
    TEST_ASSERT_FLOAT_WITHIN(0.001, 90, nearestRightAngle(80));
    TEST_ASSERT_FLOAT_WITHIN(0.001, -90, nearestRightAngle(-100));
    TEST_ASSERT_FLOAT_WITHIN(0.001, 180, nearestRightAngle(170));
    TEST_ASSERT_FLOAT_WITHIN(0.001, 0, nearestRightAngle(-20));
}

void test_front_align() {
    using namespace rescue::control;
    bool done = false;
    WheelCommand ok = frontAlign(55, 57, 55, 30, 110, done);
    TEST_ASSERT_TRUE(done);
    TEST_ASSERT_EQUAL_INT16(0, ok.left);
    // Left sensor farther: nose points right -> rotate counter-clockwise (left back, right fwd).
    WheelCommand rot = frontAlign(90, 60, 75, 30, 110, done);
    TEST_ASSERT_FALSE(done);
    TEST_ASSERT_TRUE(rot.left < rot.right);
    // Square but too far: both tracks forward.
    WheelCommand fwd = frontAlign(100, 100, 55, 30, 110, done);
    TEST_ASSERT_TRUE(fwd.left > 0 && fwd.right > 0);
    // Square but too close: both tracks backward, at least the deadband.
    WheelCommand back = frontAlign(40, 40, 55, 30, 110, done);
    TEST_ASSERT_TRUE(back.left <= -30 && back.right <= -30);
}

void test_stall_detector() {
    rescue::control::SoftwareStallDetector stall;
    stall.reset(0, 500);
    TEST_ASSERT_FALSE(stall.observeMove(0, 80, 500, true, 1000));
    TEST_ASSERT_FALSE(stall.observeMove(500, 80, 498, true, 1000));
    TEST_ASSERT_TRUE(stall.observeMove(1100, 80, 499, true, 1000));
    stall.reset(2000, 500);
    TEST_ASSERT_FALSE(stall.observeMove(2600, 80, 470, true, 1000));  // progress resets
    TEST_ASSERT_FALSE(stall.observeMove(3000, 10, 470, true, 1000));  // pwm too low
    stall.reset(4000, -1);  // MotionController::turn() resets the detector
    TEST_ASSERT_FALSE(stall.observeTurn(4000, 80, 0.5f, true, 800));
    TEST_ASSERT_TRUE(stall.observeTurn(4900, 80, 0.5f, true, 800));
    TEST_ASSERT_FALSE(stall.observeTurn(5000, 80, 40.0f, true, 800));
}

void test_config_geometry_consistency() {
    using namespace rescue::config;
    // Obstacle stop must stay below the centring distance, or every wall stop would fail.
    rescue::config::Calibration c;
    TEST_ASSERT_TRUE(c.obstacleStopMm < FRONT_WALL_TARGET_MM);
    TEST_ASSERT_TRUE(FRONT_WALL_TARGET_MM < FRONT_ALIGN_MAX_MM);
    TEST_ASSERT_TRUE(FRONT_ALIGN_MAX_MM < FRONT_WALL_THRESHOLD_MM);
    TEST_ASSERT_TRUE(SIDE_TOF_SPAN_MM < TILE_MM);
    TEST_ASSERT_TRUE(rescue::control::validImuFrame(IMU_UP_AXIS, IMU_FORWARD_AXIS));
    uint8_t tof = 0, floor = 0;
    for (const auto& slot : TODO_SENSOR_CHANNEL_MAP) {
        if (slot.kind == SensorKind::ToF) ++tof;
        if (slot.kind == SensorKind::Floor) ++floor;
        TEST_ASSERT_TRUE(slot.channel >= 0 && slot.channel <= 5);
    }
    TEST_ASSERT_EQUAL_UINT8(4, tof);
    TEST_ASSERT_EQUAL_UINT8(2, floor);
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
    RUN_TEST(test_floor_fusion_two_sensors);
    RUN_TEST(test_floor_calibration_helpers);
    RUN_TEST(test_imu_frame_mapping);
    RUN_TEST(test_drive_mix_signs);
    RUN_TEST(test_front_align);
    RUN_TEST(test_stall_detector);
    RUN_TEST(test_config_geometry_consistency);
    return UNITY_END();
}
