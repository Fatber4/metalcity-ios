#include "rt.h"
#include "system_image.h"
#include "system_test_services.h"
#include "SystemAPIProbeABI.h"
#include "aot_host_memory.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

extern const RtImageId rt_image_id;
static _Alignas(16) u8 image[SYS_IMAGE_BYTES];
static _Alignas(16) u8 stack[512];
static McSystem services;
static u8 busy, token;
static unsigned calls;

/* Exercise failure paths against the same services after the guest completes. */
static unsigned negative_checks(void) {
    uint32_t a, b, handle, newer, value;
    unsigned passed = 0;
    memset(&services, 0, sizeof services);
    if (mc_alloc(&services, 8, &a) || mc_alloc(&services, 8, &b) ||
        mc_open(&services, 1, &handle)) return 0;
    passed += mc_copy(&services, UINT32_MAX, a, 1) == MC_INVALID_ADDRESS;
    passed += mc_copy(&services, a + 1, b, UINT32_MAX) == MC_BOUNDS;
    passed += mc_read(&services, handle, a, 9, &value) == MC_BOUNDS;
    passed += mc_size(&services, 0, &value) == MC_INVALID_HANDLE;
    passed += mc_close(&services, handle, 2) == MC_INVALID_HANDLE;
    passed += mc_close(&services, handle, 1) == MC_OK;
    passed += mc_close(&services, handle, 1) == MC_INVALID_HANDLE;
    if (mc_open(&services, 1, &newer)) return 0;
    passed += newer != handle && mc_size(&services, handle, &value) == MC_INVALID_HANDLE;
    passed += mc_open(&services, 99, &value) == MC_NOT_FOUND;
    passed += mc_alloc(&services, UINT32_MAX, &value) == MC_EXHAUSTED;
    passed += mc_system_call(&services, 99, 0, 0, 0) == (0x80000000u | MC_UNSUPPORTED);
    mc_close(&services, newer, 1);
    mc_free(&services, a);
    mc_free(&services, b);
    return passed;
}

static int contains(u64 base, u64 size, u64 address, u64 length) {
    return length <= size && address >= base && address - base <= size - length;
}

void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    __builtin_trap();
#else
    _longjmp(trap_target, 1);
#endif
}

u64 system_load64(u8 *p) {
    uintptr_t address = (uintptr_t)p;
    if (address != (uintptr_t)image + SYS_IAT_RVA &&
        address != (uintptr_t)stack + 512 - 0x48 - 8) rt_trap("invalid guest load");
    return ld64(p);
}

void system_store64(u8 *p, u64 value) {
    uintptr_t address = (uintptr_t)p;
    if (address != (uintptr_t)stack + 512 - 0x48 - 8 &&
        address != (uintptr_t)stack + 512 - 0x48 - 48) rt_trap("invalid guest store");
    st64(p, value);
}

void rt_dispatch(Cpu *cpu, u64 address) {
    uintptr_t slot = (uintptr_t)stack + 512 - 0x48 - 48;
    if (address != (uintptr_t)&token || cpu->r[4] != slot || ++calls > 10 ||
        !contains((uintptr_t)image + SYS_TEXT_RVA, SYS_TEXT_BYTES, ld64((u8 *)slot), 1))
        rt_trap("invalid system import");
    cpu->r[0] = mc_system_call(&services, (u32)cpu->r[1], (u32)cpu->r[2],
                               (u32)cpu->r[8], (u32)cpu->r[9]);
    cpu->r[4] += 8;
}

EXPORT u32 metalcity_system_probe_version(void) { return 1; }

EXPORT int32_t metalcity_system_probe_run(MetalCitySystemReport *report) {
    if (!report) return 1;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 2;
    int32_t status = 3;
    memset(report, 0, sizeof *report);
    memset(&services, 0, sizeof services);
    memset(stack, 0, sizeof stack);
    memcpy(image, sys_pe_image, sizeof image);
    calls = 0;
    if (rt_image_id.size_of_image != sizeof image || rt_table_n != 1) goto cleanup;
    RtFn entry = rt_table[0].rva == SYS_ENTRY_RVA && !rt_table[0].pad ? rt_table[0].fn : NULL;
    if (!entry) goto cleanup;
    IMG = image;
    st64(image + SYS_IAT_RVA, (uintptr_t)&token);
    Cpu cpu = {0};
    cpu.r[4] = (uintptr_t)stack + 512 - 0x48;
    cpu.r[3] = 0x12345678;
#ifndef _WIN32
    if (_setjmp(trap_target)) goto cleanup;
#endif
    entry(&cpu);
    report->calls = calls;
    report->allocated = services.allocated;
    report->released = services.released;
    report->opened = services.opened;
    report->closed = services.closed;
    report->readBytes = services.read_bytes;
    report->copiedBytes = services.copied_bytes;
    report->checksum = (u32)cpu.r[0];
    report->imageBytes = sizeof image;
    for (unsigned i = 0; i < 8; ++i) report->liveAllocations += services.allocations[i].live != 0;
    for (unsigned i = 0; i < 4; ++i) report->liveHandles += services.handles[i].type != 0;
    report->negativePasses = negative_checks();
    if (cpu.r[4] == (uintptr_t)stack + 512 - 0x40 && cpu.r[3] == 0x12345678 &&
        calls == 10 && report->checksum == 394 && report->negativePasses == 11 &&
        !report->liveAllocations && !report->liveHandles)
        status = 0;
cleanup:
    IMG = NULL;
    memset(&services, 0, sizeof services);
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
