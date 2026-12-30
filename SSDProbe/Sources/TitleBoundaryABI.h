#pragma once
#include <stdint.h>

enum {
    METALCITY_BOUNDARY_RETURNED = 1,
    METALCITY_BOUNDARY_BUDGET = 2,
    METALCITY_BOUNDARY_BAD_TARGET = 3,
    METALCITY_BOUNDARY_TERMINATED = 4,
    METALCITY_BOUNDARY_ABORTED = 5,
    METALCITY_BOUNDARY_CPP_TERMINATED = 6,
    METALCITY_BOUNDARY_RUNTIME_TRAP = 7,
    METALCITY_BOUNDARY_EXCEPTION = 8,
    METALCITY_BOUNDARY_MEMORY = 9,
    METALCITY_BOUNDARY_THREAD_CANCELLED = 10,
    METALCITY_BOUNDARY_THREAD_EXIT = 11,
    METALCITY_BOUNDARY_UNRESOLVED_IMPORT = 12,
    METALCITY_BOUNDARY_ILLEGAL_INSTRUCTION = 1,
    METALCITY_BOUNDARY_CASES = 9
};

typedef struct {
    uint32_t outcome, status, checks, imports;
} MetalCityBoundaryCase;

typedef struct {
    MetalCityBoundaryCase returned, loop, invalidTarget, terminateProcess;
    MetalCityBoundaryCase abortCall, terminateCall, nestedLoop, repeated;
    MetalCityBoundaryCase runtimeTrap;
    uint32_t passed, liveAllocations, liveHandles, reserved;
} MetalCityBoundaryReport;
