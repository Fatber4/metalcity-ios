#include "system_test_services.h"

/* Resource ID 1 is immutable and shared. Each open has its own cursor. */
static const uint8_t resource[] = { 11, 23, 37, 41, 53, 67, 79, 83 };
#define RESOURCE_TYPE 1u
#define FIRST_OFFSET 16u

uint32_t mc_range(McSystem *s, uint32_t address, uint32_t size) {
    if (address < FIRST_OFFSET || address >= sizeof s->bytes) return MC_INVALID_ADDRESS;
    if (size > sizeof s->bytes - address) return MC_BOUNDS;
    for (unsigned i = 0; i < 8; ++i) {
        uint32_t start = s->allocations[i].offset, length = s->allocations[i].size;
        if (s->allocations[i].live && address >= start && address - start <= length &&
            size <= length - (address - start)) return MC_OK;
    }
    return MC_BOUNDS;
}

uint32_t mc_alloc(McSystem *s, uint32_t size, uint32_t *address) {
    if (!size || !address) return MC_INVALID_ARGUMENT;
    if (size > sizeof s->bytes - FIRST_OFFSET) return MC_EXHAUSTED;
    uint32_t offset = FIRST_OFFSET;
    /* Find a free aligned interval without relying on allocation order. */
    while (offset <= sizeof s->bytes - size) {
        uint32_t next = offset;
        for (unsigned i = 0; i < 8; ++i) {
            uint32_t start = s->allocations[i].offset, length = s->allocations[i].size;
            if (s->allocations[i].live && offset < start + length && start < offset + size) {
                uint32_t end = (start + length + 7u) & ~7u;
                if (end > next) next = end;
            }
        }
        if (next != offset) { offset = next; continue; }
        for (unsigned i = 0; i < 8; ++i) {
            if (s->allocations[i].live) continue;
            s->allocations[i].offset = offset;
            s->allocations[i].size = size;
            s->allocations[i].live = 1;
            for (uint32_t j = 0; j < size; ++j) s->bytes[offset + j] = 0;
            *address = offset;
            ++s->allocated;
            return MC_OK;
        }
        break;
    }
    return MC_EXHAUSTED;
}

uint32_t mc_free(McSystem *s, uint32_t address) {
    for (unsigned i = 0; i < 8; ++i) {
        if (s->allocations[i].live && s->allocations[i].offset == address) {
            s->allocations[i].live = 0;
            ++s->released;
            return MC_OK;
        }
    }
    return MC_INVALID_ADDRESS;
}

uint32_t mc_copy(McSystem *s, uint32_t dst, uint32_t src, uint32_t size) {
    uint32_t status = mc_range(s, dst, size);
    if (status) return status;
    status = mc_range(s, src, size);
    if (status) return status;
    if (dst > src && dst - src < size) {
        for (uint32_t i = size; i; --i) s->bytes[dst + i - 1] = s->bytes[src + i - 1];
    } else {
        for (uint32_t i = 0; i < size; ++i) s->bytes[dst + i] = s->bytes[src + i];
    }
    s->copied_bytes += size;
    return MC_OK;
}

uint32_t mc_open(McSystem *s, uint32_t resource_id, uint32_t *handle) {
    if (!handle) return MC_INVALID_ARGUMENT;
    if (resource_id != 1) return MC_NOT_FOUND;
    return mc_handle_open(s, RESOURCE_TYPE, handle);
}

uint32_t mc_handle_open(McSystem *s, uint32_t type, uint32_t *handle) {
    if (!handle || !type) return MC_INVALID_ARGUMENT;
    for (unsigned i = 0; i < 4; ++i) {
        McHandle *h = &s->handles[i];
        if (h->type || h->generation == 0xffffffu) continue;
        ++h->generation;
        h->type = type;
        h->cursor = 0;
        *handle = (h->generation << 8) | (i + 1);
        ++s->opened;
        return MC_OK;
    }
    return MC_EXHAUSTED;
}

uint32_t mc_lookup(McSystem *s, uint32_t handle, uint32_t type) {
    unsigned slot = handle & 255u;
    if (!slot || slot > 4) return MC_INVALID_HANDLE;
    McHandle *h = &s->handles[slot - 1];
    return h->type && h->type == type && h->generation == (handle >> 8) ? MC_OK : MC_INVALID_HANDLE;
}

uint32_t mc_close(McSystem *s, uint32_t handle, uint32_t type) {
    uint32_t status = mc_lookup(s, handle, type);
    if (status) return status;
    s->handles[(handle & 255u) - 1].type = 0;
    ++s->closed;
    return MC_OK;
}

uint32_t mc_read(McSystem *s, uint32_t handle, uint32_t dst, uint32_t size, uint32_t *read) {
    if (!read) return MC_INVALID_ARGUMENT;
    *read = 0;
    uint32_t status = mc_lookup(s, handle, RESOURCE_TYPE);
    if (status) return status;
    status = mc_range(s, dst, size);
    if (status) return status;
    McHandle *h = &s->handles[(handle & 255u) - 1];
    uint32_t remaining = sizeof resource - h->cursor;
    if (size > remaining) return MC_BOUNDS;
    for (uint32_t i = 0; i < size; ++i) s->bytes[dst + i] = resource[h->cursor + i];
    h->cursor += size;
    *read = size;
    s->read_bytes += size;
    return MC_OK;
}

uint32_t mc_size(McSystem *s, uint32_t handle, uint32_t *size) {
    if (!size) return MC_INVALID_ARGUMENT;
    uint32_t status = mc_lookup(s, handle, RESOURCE_TYPE);
    if (!status) *size = sizeof resource;
    return status;
}

uint32_t mc_checksum(McSystem *s, uint32_t address, uint32_t size, uint32_t *checksum) {
    if (!checksum) return MC_INVALID_ARGUMENT;
    uint32_t status = mc_range(s, address, size);
    if (status) return status;
    uint32_t sum = 0;
    for (uint32_t i = 0; i < size; ++i) sum += s->bytes[address + i];
    *checksum = sum;
    return MC_OK;
}
