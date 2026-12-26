#pragma once
#include <stdint.h>

typedef struct {
    uint64_t imageBytes, registrationNs, relocationNs, importNs, mappingNs;
    uint32_t registered, relocations, imports, bound, functions, exportsMapped, liveAllocations;
} MetalCityTitleInspection;
