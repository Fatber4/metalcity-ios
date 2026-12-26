#ifndef METALCITY_GUEST_SSD_PROBE_ABI_H
#define METALCITY_GUEST_SSD_PROBE_ABI_H
#include <stdint.h>

#define MC_SSD_TRACE_COUNT 12
#define MC_SSD_BLOCK_BYTES 4096u
#define MC_SSD_MAX_BLOCKS 2u
#define MC_SSD_READ_BYTES 256u

/* The host owns the selected file. Context and callbacks never cross into the guest. */
typedef struct {
    void *context;
    uint32_t (*open)(void *, uint64_t *);
    uint32_t (*validate)(void *);
    uint32_t (*read)(void *, uint64_t, uint8_t *, uint32_t, uint32_t *);
    uint32_t (*close)(void *);
    uint64_t (*now)(void *);
} MetalCitySSDHost;

typedef struct {
    uint64_t offset, elapsedNs;
    uint32_t requested, actual, status, checksum;
} MetalCitySSDRead;

typedef struct {
    uint64_t size, diskBytes, cacheBytes, elapsedNs;
    uint32_t calls, opened, closed, hits, misses, evictions, peakCacheBytes, residentCacheBytes;
    uint32_t temporaryBytes, guestAllocBytes, readCount, checksumCount, guestResult, terminalStatus;
    uint32_t cleanupStatus, liveHandles, liveAllocations;
    MetalCitySSDRead reads[MC_SSD_TRACE_COUNT];
} MetalCitySSDReport;

#define MC_STREAM_MIN_FILE (UINT64_C(4294967296) + 4096)
#define MC_STREAM_MAX_READ 2048u

typedef struct {
    uint64_t maxBytes, durationNs;
    uint32_t readBytes, seed, cacheBlocks;
} MetalCityStreamConfig;

typedef struct {
    MetalCitySSDReport io;
    uint64_t requested, returned, above4GiB, providerNs, lookupNs;
    uint64_t readNsTotal, readNsMin, readNsMax, failedOffset;
    uint32_t completed, verified, crossings, stop, expected, actual;
    uint32_t expectedTrace[MC_SSD_TRACE_COUNT];
} MetalCityStreamReport;

static inline uint32_t metalcity_stream_expected_at(const MetalCityStreamReport *report, unsigned index) {
    return report->expectedTrace[index];
}

static inline MetalCitySSDRead metalcity_ssd_read_at(const MetalCitySSDReport *report, unsigned index) {
    return report->reads[index];
}
#endif
