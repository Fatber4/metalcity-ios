#include "AOTProbe.h"

__attribute__((noinline, used))
uint64_t metalcity_aot_checksum(uint64_t seed, uint32_t iterations) {
    uint64_t value = seed;
    for (uint32_t index = 0; index < iterations; ++index) {
        value = value * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
        value ^= value >> 29;
    }
    return value;
}

int metalcity_aot_compiled_for_arm64(void) {
#if defined(__arm64__) || defined(__aarch64__)
    return 1;
#else
    return 0;
#endif
}
