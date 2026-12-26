#include "guest_ssd_service.h"
#include <string.h>

#define FILE_TYPE 2u
#define ERROR_BIT (UINT64_C(1) << 63)

/* The window straddles both 2 GiB and 4 GiB; the second zero-offset read hits the cache. */
static uint64_t plan(McSSD *s) {
    MetalCityStreamReport *r = s->stream;
    const uint64_t boundary = UINT64_C(1) << 32;
    uint64_t size = r->io.size;
    uint32_t status = s->host->validate(s->host->context);
    if (status) { r->io.terminalStatus = status; return ERROR_BIT | status; }
    if (size < MC_STREAM_MIN_FILE || size > INT64_MAX - MC_STREAM_MAX_READ - 4 || size % 4) {
        r->io.terminalStatus = MC_INVALID_ARGUMENT;
        return ERROR_BIT | MC_INVALID_ARGUMENT;
    }
    uint32_t length = s->config->readBytes;
    if (length > s->config->maxBytes - r->requested) { r->stop = 1; return 0; }
    if (s->host->now(s->host->context) - s->start >= s->config->durationNs) { r->stop = 2; return 0; }
    const uint64_t probes[] = {0, 0, (boundary >> 1) - length, (boundary >> 1) - 4,
        boundary - length, boundary - 4, boundary, size - 4, size, size + 4};
    if (s->planned < sizeof probes / sizeof *probes) {
        s->offset = probes[s->planned];
    } else if (s->planned % 8 != 0) {
        s->random = s->random * UINT64_C(6364136223846793005) + 1;
        s->offset = ((s->random >> 16) % ((size - length) / 4)) * 4;
    }
    ++s->planned;
    s->length = length;
    return s->offset + 1;
}

static uint32_t expected_word_sum(uint64_t offset, uint32_t length) {
    uint32_t sum = 0;
    for (uint32_t i = 0; i < length; ++i) {
        uint64_t pos = offset + i;
        uint32_t byte = (uint32_t)(pos * 13 + (pos >> 12) * 29 + (pos >> 32) * 71 + 7) & 255;
        sum += byte << ((i & 3) * 8);
    }
    return sum;
}

static void invalidate(McSSD *s) {
    memset(s->cache, 0, sizeof s->cache);
    s->next = 0;
    s->report->residentCacheBytes = 0;
}

static uint32_t read_range(McSSD *s, uint64_t handle, uint64_t offset, uint64_t packed, uint32_t *actual) {
    uint32_t dst = (uint32_t)(packed >> 32), size = (uint32_t)packed;
    if (handle != s->handle || mc_lookup(&s->memory, (uint32_t)handle, FILE_TYPE)) return MC_INVALID_HANDLE;
    if (size > (s->stream ? MC_STREAM_MAX_READ : MC_SSD_READ_BYTES)) return MC_BOUNDS;
    if (offset > INT64_MAX || size > INT64_MAX - offset) return MC_OVERFLOW;
    uint32_t status = mc_range(&s->memory, dst, size);
    if (status) return status;
    status = s->host->validate(s->host->context);
    if (status) goto failed;
    if (offset >= s->report->size || !size) return MC_OK;

    uint64_t remaining = s->report->size - offset;
    uint32_t wanted = remaining < size ? (uint32_t)remaining : size;
    uint8_t staging[MC_STREAM_MAX_READ];
    uint32_t copied = 0, cached = 0;
    while (copied < wanted) {
        uint64_t position = offset + copied;
        uint64_t base = position & ~((uint64_t)MC_SSD_BLOCK_BYTES - 1);
        uint64_t tick = s->stream ? s->host->now(s->host->context) : 0;
        unsigned slot = 0;
        while (slot < s->blocks &&
               (s->cache[slot].handle != handle || s->cache[slot].offset != base)) ++slot;
        int hit = slot != s->blocks;
        if (s->stream) s->stream->lookupNs += s->host->now(s->host->context) - tick;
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
            tick = s->stream ? s->host->now(s->host->context) : 0;
            status = s->host->read(s->host->context, base, s->cache[slot].bytes, block, &length);
            if (s->stream) s->stream->providerNs += s->host->now(s->host->context) - tick;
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
        uint64_t elapsed = s->host->now(s->host->context) - start;
        if ((!s->stream || s->planned) && r->readCount < MC_SSD_TRACE_COUNT) {
            MetalCitySSDRead *read = &r->reads[r->readCount++];
            *read = (MetalCitySSDRead){b, elapsed, (uint32_t)c, value, status, 0};
        }
        if (s->stream && s->planned) {
            MetalCityStreamReport *stream = s->stream;
            stream->requested += (uint32_t)c;
            stream->returned += value;
            stream->failedOffset = b;
            stream->readNsTotal += elapsed;
            if (!stream->completed || elapsed < stream->readNsMin) stream->readNsMin = elapsed;
            if (elapsed > stream->readNsMax) stream->readNsMax = elapsed;
            ++stream->completed;
            s->expected = expected_word_sum(b, value);
            const uint64_t boundary = UINT64_C(1) << 32;
            if (value && b + value > boundary) {
                stream->above4GiB += b >= boundary ? value : b + value - boundary;
                if (b < boundary) ++stream->crossings;
            }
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
        if (s->stream) {
            MetalCityStreamReport *stream = s->stream;
            stream->expected = s->expected;
            stream->actual = (uint32_t)a;
            if (stream->completed <= MC_SSD_TRACE_COUNT) {
                stream->expectedTrace[r->readCount - 1] = s->expected;
                r->reads[r->readCount - 1].checksum = (uint32_t)a;
            }
            if (a != s->expected) return ERROR_BIT | MC_CHANGED;
            ++stream->verified;
            return 0;
        }
        r->reads[r->readCount - 1].checksum = (uint32_t)a;
        ++r->checksumCount;
        status = MC_OK;
        break;
    case 10: return s->stream ? plan(s) : ERROR_BIT | MC_UNSUPPORTED;
    case 11: return s->stream ? s->length : ERROR_BIT | MC_UNSUPPORTED;
    case 12:
        if (!s->stream || a > UINT32_MAX || (status = mc_range(&s->memory, (uint32_t)a, 4)))
            return ERROR_BIT | MC_INVALID_ADDRESS;
        for (unsigned i = 0; i < 4; ++i) value |= (uint32_t)s->memory.bytes[(uint32_t)a + i] << (8 * i);
        return value;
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
