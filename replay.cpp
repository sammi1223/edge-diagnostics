// Feed synthetic bus transactions through the actual device codec.
#include "packet.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>

int main(int argc, char** argv) {
    const uint8_t test[] = {0xbe, 0xef};
    assert(edge::crc8(test, 2) == 0x92);
    const uint8_t standard[] = "123456789";
    assert(edge::crc16(standard, 9) == 0x29b1);
    edge::Retry policy;
    for (unsigned i = 0; i < 70000; ++i)
        assert(policy.update(edge::Status::bus_error) <= 32000);
    assert(policy.failures() == 65535);
    assert(policy.update(edge::Status::ok) == 2000 && policy.failures() == 0);

    const char* mode = argc > 1 ? argv[1] : "crc";
    edge::Retry retry;
    for (unsigned seq = 0; seq < 6; ++seq) {
        uint8_t raw[] = {0x66, 0x66, 0, 0x80, 0x00, 0};
        size_t length = 6;
        bool fault = seq >= 2 && seq <= 4;
        if (fault && !strcmp(mode, "range")) raw[0] = 0xff;
        if (fault && !strcmp(mode, "bus")) length = 3;
        raw[2] = edge::crc8(raw, 2);
        raw[5] = edge::crc8(raw + 3, 2);
        if (fault && !strcmp(mode, "crc")) raw[seq % 2 ? 0 : 3] ^= 1;
        edge::Sample s = edge::decode(raw, length);
        auto ms = retry.update(s.status);
        if (s.status == edge::Status::ok)
            assert(s.centi_c == 2500 && s.centi_rh == 5000 && ms == 2000);
        else assert(ms == (2000U << (seq - 1)));
        uint8_t frame[edge::packet_size];
        edge::encode(frame, 7, 42, seq, s, retry.failures());
        for (auto b : frame) std::printf("%02x", unsigned(b));
        std::puts("");
    }
}
