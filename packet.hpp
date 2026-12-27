#pragma once
#include "sensor.hpp"

namespace edge {
constexpr size_t packet_size = 20;
inline uint16_t crc16(const uint8_t* p, size_t count) {
    uint16_t crc = 0xffff;
    while (count--) {
        crc ^= uint16_t(*p++) << 8;
        for (int i = 0; i < 8; ++i)
            crc = (crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0);
    }
    return crc;
}
inline void put16(uint8_t* p, uint16_t value) {
    p[0] = value >> 8;
    p[1] = value & 0xff;
}
inline void put32(uint8_t* p, uint32_t value) {
    put16(p, value >> 16);
    put16(p + 2, value & 0xffff);
}
inline void encode(uint8_t (&out)[packet_size], uint16_t node, uint32_t boot,
                   uint32_t seq, Sample sample, uint16_t failures) {
    out[0] = 1;
    out[1] = static_cast<uint8_t>(sample.status);
    put16(out + 2, node);
    put32(out + 4, boot);
    put32(out + 8, seq);
    put16(out + 12, uint16_t(sample.centi_c));
    put16(out + 14, sample.centi_rh);
    put16(out + 16, failures);
    put16(out + 18, crc16(out, 18));
}
}  // namespace edge
