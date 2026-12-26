#include "guest_ssd_service.h"
#include <string.h>

#define FILE_TYPE 2u
#define ERROR_BIT (UINT64_C(1) << 63)

static void invalidate(McSSD *s) {
    memset(s->cache, 0, sizeof s->cache);
    s->next = 0;
    s->report->residentCacheBytes = 0;
}

static uint32_t read_range(McSSD *s, uint64_t handle, uint64_t offset, uint64_t packed, uint32_t *actual) {
    uint32_t dst = (uint32_t)(packed >> 32), size = (uint32_t)packed;
    if (handle != s->handle || mc_lookup(&s->memory, (uint32_t)handle, FILE_TYPE)) return MC_INVALID_HANDLE;
    if (size > MC_SSD_READ_BYTES) return MC_BOUNDS;
    if (offset > INT64_MAX || size > INT64_MAX - offset) return MC_OVERFLOW;
    uint32_t status = mc_range(&s->memory, dst, size);
    if (status) return status;
    status = s->host->validate(s->host->context);
    if (status) goto failed;
    if (offset >= s->report->size || !size) return MC_OK;

    uint64_t remaining = s->report->size - offset;
    uint32_t wanted = remaining < size ? (uint32_t)remaining : size;
    uint8_t staging[MC_SSD_READ_BYTES];
    uint32_t copied = 0, cached = 0;
    while (copied < wanted) {
        uint64_t position = offset + copied;
        uint64_t base = position & ~((uint64_t)MC_SSD_BLOCK_BYTES - 1);
        unsigned slot = 0;
        while (slot < s->blocks &&
               (s->cache[slot].handle != handle || s->cache[slot].offset != base)) ++slot;
        int hit = slot != s->blocks;
        if (hit) {
            ++s->report->hits;
        } else {
            ++s->report->misses;
            slot = s->next;
            s->next = (s->next + 1) % s->blocks;
            if (s->cache[slot].handle) {
                ++s->report->evictions;
            } else {
                s->report->residentCacheBytes += MC_SSD_BLOCK_BYTES;
                if (s->report->residentCacheBytes > s->report->peakCacheBytes)
                    s->report->peakCacheBytes = s->report->residentCacheBytes;
            }
            s->cache[slot].handle = 0;
            uint32_t length = 0;
            uint64_t available = s->report->size - base;
            uint32_t block = available < MC_SSD_BLOCK_BYTES ? (uint32_t)available : MC_SSD_BLOCK_BYTES;
            status = s->host->read(s->host->context, base, s->cache[slot].bytes, block, &length);
            if (length > block) { status = MC_IO; goto failed; }
            s->report->diskBytes += length;
            if (status) goto failed;
            status = s->host->validate(s->host->context);
            if (status) goto failed;
            if (length != block) { status = MC_CHANGED; goto failed; }
            s->cache[slot].offset = base;
            s->cache[slot].length = length;
            s->cache[slot].handle = (uint32_t)handle;
        }
        uint32_t in_block = (uint32_t)(position - base);
        uint32_t take = s->cache[slot].length - in_block;
        if (take > wanted - copied) take = wanted - copied;
        memcpy(staging + copied, s->cache[slot].bytes + in_block, take);
        if (hit) cached += take;
        copied += take;
    }
    memcpy(s->memory.bytes + dst, staging, copied);
    s->report->cacheBytes += cached;
    *actual = copied;
    return MC_OK;
failed:
    s->report->terminalStatus = status;
    invalidate(s);
    return status;
}

static uint32_t close_file(McSSD *s, uint64_t handle) {
    if (!s->handle || s->handle != handle) return MC_INVALID_HANDLE;
    uint32_t status = s->host->close(s->host->context);
    mc_close(&s->memory, s->handle, FILE_TYPE);
    ++s->report->closed;
    s->handle = 0;
    invalidate(s);
    if (status) s->report->cleanupStatus = status;
    return status;
}

uint64_t mc_ssd_call(McSSD *s, uint64_t op, uint64_t a, uint64_t b, uint64_t c) {
    uint32_t value = 0, status;
    MetalCitySSDReport *r = s->report;
    ++r->calls;
    switch (op) {
    case 1:
        status = a > UINT32_MAX ? MC_OVERFLOW : mc_alloc(&s->memory, (uint32_t)a, &value);
        if (!status) r->guestAllocBytes = (uint32_t)a;
        break;
    case 2: status = a > UINT32_MAX ? MC_INVALID_ADDRESS : mc_free(&s->memory, (uint32_t)a); break;
    case 3:
        if (a != 1) return ERROR_BIT | MC_NOT_FOUND;
        if (s->handle) return ERROR_BIT | MC_EXHAUSTED;
        status = mc_handle_open(&s->memory, FILE_TYPE, &value);
        if (status) break;
        status = s->host->open(s->host->context, &r->size);
        if (status) {
            mc_close(&s->memory, value, FILE_TYPE);
            r->terminalStatus = status;
            break;
        }
        s->handle = value;
        ++r->opened;
        if (r->size > INT64_MAX) { status = MC_OVERFLOW; r->terminalStatus = status; }
        break;
    case 4:
        if (a != s->handle || !s->handle) return ERROR_BIT | MC_INVALID_HANDLE;
        return r->size;
    case 5: {
        uint64_t start = s->host->now(s->host->context);
        status = read_range(s, a, b, c, &value);
        if (r->readCount < MC_SSD_TRACE_COUNT) {
            MetalCitySSDRead *read = &r->reads[r->readCount++];
            *read = (MetalCitySSDRead){b, s->host->now(s->host->context) - start, (uint32_t)c, value, status, 0};
        }
        break;
    }
    case 6: status = close_file(s, a); break;
    case 7:
        status = a > UINT32_MAX ? MC_INVALID_ADDRESS : mc_range(&s->memory, (uint32_t)a, 1);
        if (!status) value = s->memory.bytes[(uint32_t)a];
        break;
    case 8:
        if (!r->readCount || a > UINT32_MAX) return ERROR_BIT | MC_INVALID_ARGUMENT;
        r->reads[r->readCount - 1].checksum = (uint32_t)a;
        ++r->checksumCount;
        status = MC_OK;
        break;
    default: status = MC_UNSUPPORTED; break;
    }
    return status ? ERROR_BIT | status : value;
}

void mc_ssd_finish(McSSD *s) {
    if (s->handle) close_file(s, s->handle);
    for (unsigned i = 0; i < 8; ++i)
        if (s->memory.allocations[i].live) mc_free(&s->memory, s->memory.allocations[i].offset);
    s->report->liveHandles = s->handle != 0;
    for (unsigned i = 0; i < 8; ++i) s->report->liveAllocations += s->memory.allocations[i].live != 0;
}
