#pragma once

#include <stddef.h>
#include <stdint.h>

namespace rescue::link {

inline size_t cobsEncode(const uint8_t* input, size_t size, uint8_t* output, size_t capacity) {
    if (capacity < size + 2) {
        return 0;
    }
    size_t readIndex = 0;
    size_t writeIndex = 1;
    size_t codeIndex = 0;
    uint8_t code = 1;
    while (readIndex < size) {
        if (input[readIndex] == 0) {
            output[codeIndex] = code;
            codeIndex = writeIndex++;
            code = 1;
            ++readIndex;
        } else {
            if (writeIndex >= capacity) {
                return 0;
            }
            output[writeIndex++] = input[readIndex++];
            if (++code == 0xFF) {
                output[codeIndex] = code;
                codeIndex = writeIndex++;
                code = 1;
            }
        }
    }
    if (writeIndex > capacity) {
        return 0;
    }
    output[codeIndex] = code;
    return writeIndex;
}

inline size_t cobsDecode(const uint8_t* input, size_t size, uint8_t* output, size_t capacity) {
    size_t readIndex = 0;
    size_t writeIndex = 0;
    while (readIndex < size) {
        const uint8_t code = input[readIndex++];
        if (code == 0 || readIndex + code - 1 > size) {
            return 0;
        }
        for (uint8_t index = 1; index < code; ++index) {
            if (writeIndex >= capacity) {
                return 0;
            }
            output[writeIndex++] = input[readIndex++];
        }
        if (code != 0xFF && readIndex < size) {
            if (writeIndex >= capacity) {
                return 0;
            }
            output[writeIndex++] = 0;
        }
    }
    return writeIndex;
}

}  // namespace rescue::link
