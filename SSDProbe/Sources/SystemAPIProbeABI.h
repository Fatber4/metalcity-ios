#ifndef METALCITY_SYSTEM_API_PROBE_ABI_H
#define METALCITY_SYSTEM_API_PROBE_ABI_H
#include <stdint.h>
typedef struct {
    uint32_t calls, allocated, released, opened, closed, readBytes, copiedBytes;
    uint32_t checksum, negativePasses, liveAllocations, liveHandles, imageBytes;
} MetalCitySystemReport;
#endif
