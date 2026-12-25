/* Host glue for the pinned generated rt.h/table ABI. The guest computation
   lives entirely in the translation units emitted by baremetal-recomp. */
#include "rt.h"

#define ABI_VERSION 1u
#define STACK_BYTES 512u
#define STACK_GUARD 0xb74544cbf106e30eull

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
/* The COFF differential-check DLL uses /nodefaultlib and no C runtime. */
void *memcpy(void *dst, const void *src, size_t count) {
    volatile u8 *out = dst;
    const volatile u8 *in = src;
    for (size_t i = 0; i < count; ++i) out[i] = in[i];
    return dst;
}

void *memset(void *dst, int value, size_t count) {
    volatile u8 *out = dst;
    for (size_t i = 0; i < count; ++i) out[i] = (u8)value;
    return dst;
}
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

extern const RtImageId rt_image_id;
static _Alignas(16) u8 image[METALCITY_IMAGE_BYTES];
static u8 busy;

/* Fixture-only address anchor. No section data is accessed by the two lifted
   functions. H(va) forms a guest return address and stack accesses use rsp. */
void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    /* A trap fails the isolated differential-test process. */
    __builtin_trap();
#else
    _longjmp(trap_target, 1);
#endif
}

EXPORT u32 metalcity_aot_abi_version(void) {
    return ABI_VERSION;
}

EXPORT int32_t metalcity_aot_run(u32 seed, u32 count, u32 *output) {
    if (!output || count > 32) return 1;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 2;
    int32_t status = 3;
    if (rt_image_id.size_of_image != sizeof image) goto cleanup;

    RtFn entry = NULL;
    for (unsigned i = 0; i < rt_table_n; ++i) {
        if (rt_table[i].rva == METALCITY_ENTRY_RVA && !rt_table[i].pad) {
            entry = rt_table[i].fn;
            break;
        }
    }
    if (!entry) goto cleanup;

    IMG = image;
    Cpu cpu = {0};
    _Alignas(16) u64 stack[STACK_BYTES / sizeof(u64)];
    stack[0] = STACK_GUARD;
    stack[STACK_BYTES / sizeof(u64) - 1] = STACK_GUARD;
    /* Entry rsp is 8 mod 16. Leave return address and home space above it. */
    u8 *stack_entry = (u8 *)stack + STACK_BYTES - 0x48;
    st64(stack_entry, 0);
    cpu.r[4] = (uintptr_t)stack_entry;
    cpu.r[1] = seed;
    cpu.r[2] = count;
#ifndef _WIN32
    if (_setjmp(trap_target)) {
        status = 4;
        goto cleanup;
    }
#endif
    entry(&cpu);
    if (cpu.r[4] != (uintptr_t)(stack_entry + 8) ||
        stack[0] != STACK_GUARD || stack[STACK_BYTES / sizeof(u64) - 1] != STACK_GUARD ||
        cpu.r[0] > UINT32_MAX) {
        status = 5;
        goto cleanup;
    }
    *output = (u32)cpu.r[0];
    status = 0;
cleanup:
    IMG = NULL;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
