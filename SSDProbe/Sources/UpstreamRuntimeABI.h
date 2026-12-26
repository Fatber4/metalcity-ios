#pragma once
#include <stdint.h>

typedef struct {
    uint64_t gameBase, engineBase, gameBytes, engineBytes;
    uint32_t registered, relocations, imports, outputs[2], expected[2];
    uint32_t checks, liveAllocations, liveHandles;
} MetalCityUpstreamReport;
