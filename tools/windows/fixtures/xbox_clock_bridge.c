#include "rt.h"
#include "xbox_clock_image.h"
#include "XboxClockABI.h"
#include "aot_host_memory.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

#define ENTRY_SP (512u - 0x48u)
#define IMPORT_SP (ENTRY_SP - 80u)
#define FREQUENCY 1000000000ull
extern const RtImageId rt_image_id;
static _Alignas(16) u8 image[CLOCK_IMAGE_BYTES], stack[512];
static u8 busy, tokens[3];
static MetalCityXboxClockNow now_ns;
static MetalCityXboxClockReport *report;
static uint64_t origin;
static unsigned counters, ticks;

void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    __builtin_trap();
#else
    _longjmp(trap_target, 1);
#endif
}

static int stack_slot(uintptr_t address) {
    uintptr_t base = (uintptr_t)stack;
    return address == base + ENTRY_SP || address == base + ENTRY_SP - 8 ||
        address == base + ENTRY_SP - 16 || address == base + IMPORT_SP + 40 ||
        address == base + IMPORT_SP + 48;
}

u64 system_load64(u8 *p) {
    uintptr_t address = (uintptr_t)p;
    if (!stack_slot(address) && address != (uintptr_t)image + CLOCK_FREQ_IAT &&
        address != (uintptr_t)image + CLOCK_COUNTER_IAT && address != (uintptr_t)image + CLOCK_TICKS_IAT)
        rt_trap("invalid clock guest load");
    return ld64(p);
}

void system_store64(u8 *p, u64 value) {
    uintptr_t address = (uintptr_t)p;
    if (address != (uintptr_t)stack + ENTRY_SP - 8 && address != (uintptr_t)stack + ENTRY_SP - 16 &&
        address != (uintptr_t)stack + IMPORT_SP) rt_trap("invalid clock guest store");
    st64(p, value);
}

static int import_index(uint64_t address) {
    for (int i = 0; i < 3; ++i) if (address == (uintptr_t)&tokens[i]) return i;
    return -1;
}

/* Adapt host_posix.rs and baremetal-gpu/src/clock.rs at e704259.
   The upstream HLE uses a 1 GHz monotonic clock and converts elapsed ticks to ms.
   This fixture supplies its host clock and validates the output slot before writing. */
void rt_dispatch(Cpu *cpu, u64 target) {
    uintptr_t slot = (uintptr_t)stack + IMPORT_SP;
    u64 resume = ld64((u8 *)slot), text = (uintptr_t)image + CLOCK_TEXT_RVA;
    int api = import_index(target);
    if (api < 0 || cpu->r[4] != slot || report->calls >= 7 ||
        resume < text || resume - text >= CLOCK_TEXT_BYTES) rt_trap("invalid clock import");
    ++report->calls;
    cpu->r[4] += 8;
    if (api == 2) {
        u64 value = (now_ns() - origin) / 1000000u;
        if (!ticks++) report->tickFirst = value;
        report->tickLast = cpu->r[0] = value;
        return;
    }
    uintptr_t output = slot + (api == 0 ? 40 : 48);
    if (cpu->r[1] != output) {
        ++report->rejectedPointers;
        cpu->r[0] = 0;
        return;
    }
    u64 value = api == 0 ? FREQUENCY : now_ns() - origin;
    if (api == 0) report->frequency = value;
    else {
        if (!counters++) report->counterFirst = value;
        report->counterLast = value;
    }
    st64((u8 *)output, value);
    cpu->r[0] = 1;
}

EXPORT u32 metalcity_xbox_clock_version(void) { return 1; }

EXPORT int32_t metalcity_xbox_clock_run(MetalCityXboxClockNow clock, MetalCityXboxClockReport *result) {
    if (!clock || !result) return 1;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 2;
    memset(result, 0, sizeof *result);
    result->guestResult = UINT32_MAX;
    result->rejectedImports = import_index(0) < 0 && import_index((uintptr_t)image) < 0;
    memset(stack, 0, sizeof stack);
    memcpy(image, clock_pe_image, sizeof image);
    report = result;
    now_ns = clock;
    origin = clock();
    counters = ticks = 0;
    if (rt_image_id.size_of_image != sizeof image || rt_table_n != 1 ||
        rt_table[0].rva != CLOCK_ENTRY_RVA || rt_table[0].pad) goto cleanup;
    IMG = image;
    st64(image + CLOCK_FREQ_IAT, (uintptr_t)&tokens[0]);
    st64(image + CLOCK_COUNTER_IAT, (uintptr_t)&tokens[1]);
    st64(image + CLOCK_TICKS_IAT, (uintptr_t)&tokens[2]);
    Cpu cpu = {0};
    cpu.r[1] = 1;
    cpu.r[4] = (uintptr_t)stack + ENTRY_SP;
#ifndef _WIN32
    if (_setjmp(trap_target)) goto cleanup;
#endif
    rt_table[0].fn(&cpu);
    if (cpu.r[4] == (uintptr_t)stack + ENTRY_SP + 8)
        result->guestResult = (u32)cpu.r[0];
cleanup:
    IMG = NULL;
    report = NULL;
    now_ns = NULL;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return result->guestResult || result->calls != 7 || result->rejectedPointers != 2 ||
        !result->rejectedImports || counters != 2 || ticks != 2 ? 3 : 0;
}
