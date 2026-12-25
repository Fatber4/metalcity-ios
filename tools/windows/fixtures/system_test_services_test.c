#include "system_test_services.h"
#define assert(condition) do { if (!(condition)) return __LINE__; } while (0)

__declspec(dllexport) int metalcity_system_service_tests(void) {
    static McSystem s;
    volatile uint8_t *clear = (volatile uint8_t *)&s;
    for (unsigned i = 0; i < sizeof s; ++i) clear[i] = 0;
    uint32_t a, b, h, newer, n, sum;
    assert(mc_alloc(&s, 8, &a) == MC_OK);
    assert(mc_alloc(&s, 8, &b) == MC_OK);
    assert(mc_open(&s, 1, &h) == MC_OK);
    assert(mc_read(&s, h, a, 9, &n) == MC_BOUNDS);
    assert(mc_read(&s, h, a, 7, &n) == MC_OK && n == 7);
    assert(mc_copy(&s, b, a, 7) == MC_OK);
    assert(mc_checksum(&s, b, 7, &sum) == MC_OK && sum == 311);
    assert(mc_size(&s, h, &n) == MC_OK && n == 8);
    assert(mc_close(&s, h, 2) == MC_INVALID_HANDLE);
    assert(mc_close(&s, h, 1) == MC_OK);
    assert(mc_close(&s, h, 1) == MC_INVALID_HANDLE);
    assert(mc_open(&s, 1, &newer) == MC_OK && newer != h);
    assert(mc_size(&s, h, &n) == MC_INVALID_HANDLE);
    assert(mc_open(&s, 99, &h) == MC_NOT_FOUND);
    assert(mc_copy(&s, UINT32_MAX, a, 1) == MC_INVALID_ADDRESS);
    assert(mc_copy(&s, a + 7, b, UINT32_MAX) == MC_BOUNDS);
    assert(mc_free(&s, a) == MC_OK && mc_free(&s, b) == MC_OK);
    assert(mc_copy(&s, a, b, 1) == MC_BOUNDS);
    assert(mc_close(&s, newer, 1) == MC_OK);
    assert(mc_alloc(&s, UINT32_MAX, &a) == MC_EXHAUSTED);
    assert(s.allocated == s.released && s.opened == s.closed);
    assert(mc_system_call(&s, 99, 0, 0, 0) == (0x80000000u | MC_UNSUPPORTED));
    return 0;
}
