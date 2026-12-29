#pragma once
#ifndef METALCITY_TITLE_INSPECTION_ABI_H
#define METALCITY_TITLE_INSPECTION_ABI_H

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

typedef struct {
    uint64_t elapsedNs, memoryChecks, faultAddress, faultWidth;
    uint32_t entryRVA, outcome, status, checkpoints, imports;
    uint32_t faultAccess, sourceUnit, sourceLine;
} MetalCityTitleAttachStage;

typedef struct {
    MetalCityTitleAttachStage dependencyAttach, primaryAttach, primaryDetach, dependencyDetach;
    uint64_t benchmarkRawNs, benchmarkCheckedNs;
    uint32_t benchmarkReads;
    uint32_t eligibility, attached, detached, releasedAllocations, releasedSlots;
    uint32_t liveAllocations, liveSlots;
} MetalCityTitleAttachReport;

typedef struct {
    MetalCityTitleInspection inspection;
    MetalCityTitleAttachStage attach, detach;
    uint32_t crossBindings, tlsIndex, tlsCallbacks, blocker;
} MetalCityTitleGroupModule;

typedef struct {
    uint64_t elapsedNs, imageBytes;
    uint32_t registered, bound, attached, detached, tlsBlocks, liveAllocations, liveSlots;
} MetalCityTitleGroupReport;

enum {
    METALCITY_TITLE_PROBE_XMEM_TABLE = 1u,
    METALCITY_TITLE_PROBE_FORMAT = 2u,
    METALCITY_TITLE_PROBE_ROOT_BLOB = 4u,
    METALCITY_TITLE_PROBE_XMEM_QUERY = 8u,
};

typedef struct {
    MetalCityTitleGroupReport group;
    uint32_t entryBlocker, entryAttempted, processContextReady, reserved;
} MetalCityTitleProcessReport;

typedef struct {
    void *context;
    uint32_t (*open)(void *, uint32_t, const char *, uint64_t *);
    uint32_t (*read)(void *, uint32_t, uint64_t, uint8_t *, uint32_t, uint32_t *);
    uint32_t (*close)(void *, uint32_t);
} MetalCityTitleFileHost;

typedef struct {
    void *context;
    uint32_t (*open)(void *, uint32_t, const char *, uint32_t, uint64_t *);
    uint32_t (*read)(void *, uint32_t, uint64_t, uint8_t *, uint32_t, uint32_t *);
    uint32_t (*write)(void *, uint32_t, uint64_t, const uint8_t *, uint32_t);
    uint32_t (*sync)(void *, uint32_t);
    uint32_t (*close)(void *, uint32_t);
} MetalCityTitleScratchHost;

typedef struct {
    MetalCityTitleProcessReport process;
    uint32_t filesOpened, filesClosed, fileReads, fileError;
    uint32_t storageProbePassed, storageProbeError;
} MetalCityTitleStorageReport;

typedef struct {
    MetalCityTitleStorageReport storage;
    uint32_t scratchProbePassed, scratchProbeError;
} MetalCityTitleWritableReport;

#endif
