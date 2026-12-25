#include "system_test_services.h"

/* Win64 import signature uint32_t system_call(uint32_t op, uint32_t a,
   uint32_t b, uint32_t c). High bit signals an error, low bits contain status.
   The caller owns and resets the service context for each diagnostic. */
uint32_t mc_system_call(McSystem *system, uint32_t op, uint32_t a, uint32_t b, uint32_t c) {
    uint32_t value = 0, status;
    switch (op) {
    case 1: status = mc_alloc(system, a, &value); break;
    case 2: status = mc_free(system, a); break;
    case 3: status = mc_copy(system, a, b, c); break;
    case 4: status = mc_open(system, a, &value); break;
    case 5: status = mc_lookup(system, a, b); break;
    case 6: status = mc_close(system, a, b); break;
    case 7: status = mc_read(system, a, b, c, &value); break;
    case 8: status = mc_size(system, a, &value); break;
    case 9: status = mc_checksum(system, a, b, &value); break;
    default: status = MC_UNSUPPORTED; break;
    }
    return status ? (0x80000000u | status) : value;
}
