#pragma once
#include <stdint.h>

typedef struct {
    uint64_t imageBytes, registrationNs, relocationNs, importNs, mappingNs;
    uint32_t registered, relocations, imports, bound, functions, exportsMapped, liveAllocations;
    uint32_t supported, invalidBindings, unresolved, liveHandles;
    uint64_t bindingNs;
} MetalCityTitleInspection;

typedef struct {
    uint64_t primaryGuestBase, dependencyGuestBase;
    uint32_t primaryCrossBindings, dependencyCrossBindings;
} MetalCityTitlePairDetails;
