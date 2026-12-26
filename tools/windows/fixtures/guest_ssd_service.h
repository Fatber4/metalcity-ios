#ifndef METALCITY_GUEST_SSD_SERVICE_H
#define METALCITY_GUEST_SSD_SERVICE_H
#include "GuestSSDProbeABI.h"
#include "system_test_services.h"

typedef struct {
    McSystem memory;
    const MetalCitySSDHost *host;
    MetalCitySSDReport *report;
    uint32_t handle, blocks;
    struct {
        uint64_t offset;
        uint32_t handle, length;
        uint8_t bytes[MC_SSD_BLOCK_BYTES];
    } cache[MC_SSD_MAX_BLOCKS];
    uint32_t next;
    const MetalCityStreamConfig *config;
    MetalCityStreamReport *stream;
    uint64_t start, offset, random;
    uint32_t length, expected, planned;
} McSSD;

uint64_t mc_ssd_call(McSSD *, uint64_t op, uint64_t a, uint64_t b, uint64_t c);
void mc_ssd_finish(McSSD *);
#endif
