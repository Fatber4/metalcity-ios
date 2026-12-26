#ifndef METALCITY_SYSTEM_TEST_SERVICES_H
#define METALCITY_SYSTEM_TEST_SERVICES_H
#include <stdint.h>

/* Synthetic MetalCitySystemTest ABI v1. All addresses are guest offsets. */
enum McStatus {
    MC_OK, MC_INVALID_ARGUMENT, MC_INVALID_ADDRESS, MC_BOUNDS, MC_INVALID_HANDLE,
    MC_NOT_FOUND, MC_EXHAUSTED, MC_UNSUPPORTED,
    MC_IO, MC_PERMISSION, MC_CHANGED, MC_CANCELLED, MC_OVERFLOW
};
typedef struct {
    uint32_t generation, type, cursor;
} McHandle;
typedef struct {
    uint8_t bytes[4096];
    struct { uint32_t offset, size, live; } allocations[8];
    McHandle handles[4];
    uint32_t allocated, released, opened, closed, read_bytes, copied_bytes;
} McSystem;

uint32_t mc_alloc(McSystem *, uint32_t size, uint32_t *address);
uint32_t mc_range(McSystem *, uint32_t address, uint32_t size);
uint32_t mc_handle_open(McSystem *, uint32_t type, uint32_t *handle);
uint32_t mc_free(McSystem *, uint32_t address);
uint32_t mc_copy(McSystem *, uint32_t destination, uint32_t source, uint32_t size);
uint32_t mc_open(McSystem *, uint32_t resource, uint32_t *handle);
uint32_t mc_lookup(McSystem *, uint32_t handle, uint32_t type);
uint32_t mc_close(McSystem *, uint32_t handle, uint32_t type);
uint32_t mc_read(McSystem *, uint32_t handle, uint32_t destination, uint32_t size, uint32_t *read);
uint32_t mc_size(McSystem *, uint32_t handle, uint32_t *size);
uint32_t mc_checksum(McSystem *, uint32_t address, uint32_t size, uint32_t *checksum);
uint32_t mc_system_call(McSystem *, uint32_t op, uint32_t a, uint32_t b, uint32_t c);
#endif
