#include <stdint.h>
/* Native link provider for the synthetic import library. */
#include "system_test_services.h"
#ifdef _WIN32
__declspec(dllexport)
#endif
uint32_t metalcity_system_call(uint32_t op, uint32_t a, uint32_t b, uint32_t c) {
    static McSystem system;
    return mc_system_call(&system, op, a, b, c);
}
