// @file calibration_store.h
// @brief EEPROM persistence for Calibration parameters protected by magic and CRC16.
#pragma once

#include <EEPROM.h>
#include "config.h"
#include "link/crc16.h"

namespace rescue::drivers {

class CalibrationStore {
public:
    static void load(config::Calibration& calibration) {
        Record record;
        EEPROM.get(0, record);
        const uint16_t crc = link::crc16Ccitt(
            reinterpret_cast<const uint8_t*>(&record.data), sizeof(record.data));
        // Ignore uninitialized or corrupted EEPROM so defaults remain active.
        if (record.magic == MAGIC && record.crc == crc) {
            calibration = record.data;
        }
    }

    static void save(const config::Calibration& calibration) {
        Record record;
        record.magic = MAGIC;
        record.data = calibration;
        record.crc = link::crc16Ccitt(
            reinterpret_cast<const uint8_t*>(&record.data), sizeof(record.data));
        EEPROM.put(0, record);
    }

private:
    // Bump when config::Calibration changes layout, so old EEPROM content is ignored.
    static constexpr uint32_t MAGIC = 0x52434A32UL;
    struct Record {
        uint32_t magic;
        config::Calibration data;
        uint16_t crc;
    };
};

}  // namespace rescue::drivers
