#pragma once
#include <stddef.h>
#include <stdint.h>

namespace edge {
enum class Status : uint8_t { ok, bus_error, bad_crc, out_of_range };
struct Sample {
    Status status;
    int16_t centi_c;
    uint16_t centi_rh;
};

inline uint8_t crc8(const uint8_t* data, size_t count) {
    uint8_t crc = 0xff;
    while (count--) {
        crc ^= *data++;
        for (int i = 0; i < 8; ++i)
            crc = (crc << 1) ^ ((crc & 0x80) ? 0x31 : 0);
    }
    return crc;
}

inline uint16_t word(const uint8_t* p) {
    return (uint16_t(p[0]) << 8) | p[1];
}

// Accept only complete pairs. A stale value must never look like a new sample.
inline Sample decode(const uint8_t* data, size_t count) {
    if (!data || count != 6) return {Status::bus_error, 0, 0};
    if (crc8(data, 2) != data[2] || crc8(data + 3, 2) != data[5])
        return {Status::bad_crc, 0, 0};
    int32_t t = int32_t((17500UL * word(data) + 32767) / 65535) - 4500;
    uint32_t rh = (10000UL * word(data + 3) + 32767) / 65535;
    if (t < -4000 || t > 12500) return {Status::out_of_range, 0, 0};
    return {Status::ok, int16_t(t), uint16_t(rh)};
}

class Retry {
    uint16_t failures_ = 0;
public:
    uint16_t failures() const { return failures_; }
    uint32_t update(Status status) {
        if (status == Status::ok) failures_ = 0;
        else if (failures_ != UINT16_MAX) ++failures_;
        return 2000UL << (failures_ > 4 ? 4 : failures_);
    }
};
}  // namespace edge
