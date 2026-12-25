#ifndef METALCITY_AOT_MULTI_MODULE_ABI_H
#define METALCITY_AOT_MULTI_MODULE_ABI_H
#include <stdint.h>

typedef struct {
    uint64_t gameBase, engineBase, exportAddress;
    int64_t gameDelta, engineDelta;
    uint32_t gameRelocations, engineRelocations, registered, calls, returns;
    uint32_t output, gameBytes, engineBytes, runtimeBytes, engineReads;
    uint32_t firstReturn, secondReturn;
} MetalCityAOTMultiModuleReport;
#endif
