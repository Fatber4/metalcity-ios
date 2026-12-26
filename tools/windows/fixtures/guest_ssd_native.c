#include "guest_ssd_service.h"
#include <string.h>

static McSSD services;

__declspec(dllexport) void guest_ssd_prepare(const MetalCitySSDHost *host, unsigned blocks, MetalCitySSDReport *report) {
    memset(&services, 0, sizeof services);
    memset(report, 0, sizeof *report);
    services.host = host;
    services.report = report;
    services.blocks = blocks;
}

__declspec(dllexport) void guest_ssd_finish(void) {
    mc_ssd_finish(&services);
}

__declspec(dllexport) uint64_t metalcity_guest_file_call(uint64_t op, uint64_t a, uint64_t b, uint64_t c) {
    return mc_ssd_call(&services, op, a, b, c);
}

/* Freestanding COFF provider. */
void *memcpy(void *dst, const void *src, size_t count) {
    volatile uint8_t *out = dst;
    const volatile uint8_t *in = src;
    for (size_t i = 0; i < count; ++i) out[i] = in[i];
    return dst;
}

void *memset(void *dst, int value, size_t count) {
    volatile uint8_t *out = dst;
    for (size_t i = 0; i < count; ++i) out[i] = (uint8_t)value;
    return dst;
}
