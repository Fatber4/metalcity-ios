#ifndef METALCITY_AOT_RUNTIME_ABI_H
#define METALCITY_AOT_RUNTIME_ABI_H

#include <stdint.h>

/* Shared between the Windows-built framework and Swift. */
typedef struct {
    int64_t relocationDelta;
    uint32_t relocationCount;
    uint32_t imageBytes;
    uint32_t dispatchCount;
    uint32_t targetRVA;
    uint32_t importCalls;
    uint32_t importArgument;
    uint32_t importReturn;
    uint32_t output;
    uint32_t mapped;
    uint32_t runtimeMetadataBytes;
} MetalCityAOTRuntimeReport;

#endif
