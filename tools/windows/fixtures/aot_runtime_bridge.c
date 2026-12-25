/* Fixture-only adapter for the pinned BareMetalVI rt.h and RtEntry ABI. */
#include "rt.h"
#include "aot_runtime_image.h"
#include "AOTRuntimeABI.h"
#include "aot_host_memory.h"

#define STACK_BYTES 512u
#define STACK_GUARD 0xb74544cbf106e30eull

enum { INVALID = 1, BUSY, IMAGE_ERROR, BAD_TARGET, MISSING_IMPORT, BAD_SIGNATURE, TRAP };
enum ImportABI { IMPORT_MISSING, IMPORT_U32_U32, IMPORT_UNSUPPORTED };
typedef u32 (*Transform)(u32);
extern u32 metalcity_host_transform(u32);
extern const RtImageId rt_image_id;

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

static _Alignas(16) u8 image[MC_IMAGE_BYTES];
static _Alignas(16) u8 import_token;
static u8 busy;
static struct {
    uintptr_t stack;
    uintptr_t call_slot;
    MetalCityAOTRuntimeReport *report;
    enum ImportABI import_abi;
    int32_t status;
} runtime;

_Static_assert(sizeof(Cpu) == 656, "Pinned Cpu layout");
_Static_assert(sizeof(MetalCityAOTRuntimeReport) == 48, "Runtime report layout");

/* Bounds checks use integers. The mapped image has an RVA namespace, and its
   addresses are only host pointers after validation against that image. */
static int contains(u64 base, u64 size, u64 address, u64 length) {
    return length <= size && address >= base && address - base <= size - length;
}

void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    __builtin_trap(); /* The Windows tester runs in an isolated child process. */
#else
    _longjmp(trap_target, 1);
#endif
}

u32 metalcity_checked_sld32(const u8 *pointer) {
    if (!contains((uintptr_t)image + MC_DATA_RVA, MC_DATA_BYTES, (uintptr_t)pointer, 4))
        rt_trap("guest u32 read outside initialized data");
    return ld32(pointer);
}

u64 metalcity_checked_sld64(const u8 *pointer) {
    uintptr_t address = (uintptr_t)pointer;
    if (!contains((uintptr_t)image + MC_DATA_RVA, MC_DATA_BYTES, address, 8) &&
        address != (uintptr_t)image + MC_IAT_RVA)
        rt_trap("guest u64 read outside initialized data and import slot");
    return ld64(pointer);
}

void metalcity_checked_st64(u8 *pointer, u64 value) {
    if ((uintptr_t)pointer != runtime.call_slot ||
        !contains(runtime.stack + 8, STACK_BYTES - 16, (uintptr_t)pointer, 8))
        rt_trap("guest write outside call stack slot");
    st64(pointer, value);
}

static int relocate(u64 mapped, MetalCityAOTRuntimeReport *report) {
    u64 distance = mapped < MC_PREFERRED ? MC_PREFERRED - mapped : mapped - MC_PREFERRED;
    if (!distance || distance > INT64_MAX || mapped > UINT64_MAX - sizeof image) return 0;
    report->relocationDelta = mapped < MC_PREFERRED ? -(int64_t)distance : (int64_t)distance;
    u32 end = MC_RELOC_RVA + MC_RELOC_BYTES;
    u64 previous = 0;
    for (u32 cursor = MC_RELOC_RVA; cursor < end;) {
        if (end - cursor < 8) return 0;
        u32 page = ld32(image + cursor), size = ld32(image + cursor + 4);
        if ((page & 0xfff) || page >= sizeof image || size < 8 || size > end - cursor || (size & 3))
            return 0;
        for (u32 offset = 8; offset < size; offset += 2) {
            u32 record = ld16(image + cursor + offset);
            if (record == 0) continue; /* ABSOLUTE padding */
            u64 rva = (u64)page + (record & 0xfff);
            if ((record >> 12) != 10 || (rva & 7) || rva <= previous ||
                !contains(MC_DATA_RVA, MC_DATA_BYTES, rva, 8)) return 0;
            u64 preferred_pointer = ld64(image + rva);
            if (!contains(MC_PREFERRED, sizeof image, preferred_pointer, 1)) return 0;
            st64(image + rva, mapped + (preferred_pointer - MC_PREFERRED));
            previous = rva;
            ++report->relocationCount;
        }
        cursor += size;
    }
    return report->relocationCount == 3;
}

static RtFn resolve_guest(u32 rva) {
    for (unsigned index = 0; index < rt_table_n; ++index) {
        const RtEntry *entry = &rt_table[index];
        if (entry->rva == rva && !entry->pad) return entry->fn;
    }
    return NULL;
}

/* The lifted call pushes H(next_ip) and spills registers before dispatch.
   The leaf or host thunk consumes precisely that guest return slot. */
void rt_dispatch(Cpu *cpu, u64 address) {
    MetalCityAOTRuntimeReport *report = runtime.report;
    if (++report->dispatchCount != 1 || cpu->r[4] != runtime.call_slot ||
        !contains((uintptr_t)image + MC_TEXT_RVA, MC_TEXT_BYTES,
                  ld64((const u8 *)runtime.call_slot), 1)) rt_trap("invalid dispatch stack");

    if (address == (uintptr_t)&import_token) {
        report->targetRVA = MC_IAT_RVA;
        if (runtime.import_abi == IMPORT_MISSING) {
            runtime.status = MISSING_IMPORT;
        } else if (runtime.import_abi != IMPORT_U32_U32) {
            runtime.status = BAD_SIGNATURE;
        } else {
            Transform binding = metalcity_host_transform;
            report->importArgument = (u32)cpu->r[1]; /* Win64 ECX */
            report->importReturn = binding(report->importArgument);
            report->importCalls++;
            cpu->r[0] = report->importReturn; /* zero-extend EAX into RAX */
        }
        cpu->r[4] += 8;
        return;
    }
    if (contains((uintptr_t)image, sizeof image, address, 1)) {
        report->targetRVA = (u32)(address - (uintptr_t)image);
        if (report->targetRVA == MC_FIRST_RVA || report->targetRVA == MC_SECOND_RVA) {
            RtFn target = resolve_guest(report->targetRVA);
            if (target) {
                target(cpu);
                return;
            }
        }
    }
    runtime.status = BAD_TARGET;
    cpu->r[4] += 8;
}

static int32_t relocation_check(u32 mode, MetalCityAOTRuntimeReport *report) {
    if (mode == 10) st16(image + MC_RELOC_RVA + 8, 0xaff8); /* outside initialized data */
    if (mode == 11) st32(image + MC_RELOC_RVA + 4, MC_RELOC_BYTES + 4);
    if (mode == 12) st16(image + MC_RELOC_RVA + 8, 0x3000); /* unsupported HIGHLOW */
    if (mode == 13) st16(image + MC_RELOC_RVA + 8, 0xa001); /* unaligned DIR64 */
    u64 base = mode == 8 ? MC_PREFERRED + 0x10000 : MC_PREFERRED - 0x10000;
    if (mode == 14) base = UINT64_MAX - 7;
    if (!relocate(base, report)) return IMAGE_ERROR;
    /* Check patched bytes for both virtual deltas without dereferencing them. */
    return ld64(image + MC_DATA_RVA) == base + MC_DATA_RVA + 24 &&
           ld64(image + MC_DATA_RVA + 8) == base + MC_FIRST_RVA &&
           ld64(image + MC_DATA_RVA + 16) == base + MC_SECOND_RVA ? 0 : IMAGE_ERROR;
}

EXPORT u32 metalcity_aot_runtime_version(void) {
    return 2;
}

EXPORT int32_t metalcity_aot_runtime_run(u32 seed, u32 mode, MetalCityAOTRuntimeReport *report) {
    if (!report || mode > 14) return INVALID;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return BUSY;
    int32_t status = IMAGE_ERROR;
    memset(report, 0, sizeof *report);
    report->imageBytes = sizeof image;
    report->runtimeMetadataBytes = sizeof runtime + sizeof(rt_table[0]) * rt_table_n + sizeof rt_image_id;
    memcpy(image, mc_pe_image, sizeof image);
    if (mode >= 8) {
        status = relocation_check(mode, report);
        goto cleanup;
    }
    if (rt_image_id.size_of_image != sizeof image || rt_table_n != 3 ||
        !relocate((uintptr_t)image, report)) goto cleanup;
    RtFn entry = resolve_guest(MC_ENTRY_RVA);
    if (!entry) goto cleanup;
    IMG = image;
    st64(image + MC_IAT_RVA, (uintptr_t)&import_token);
    report->mapped = 1;
    Cpu cpu = {0};
    _Alignas(16) u64 stack[STACK_BYTES / 8] = {0};
    stack[0] = stack[STACK_BYTES / 8 - 1] = STACK_GUARD;
    uintptr_t start = (uintptr_t)stack + STACK_BYTES - 0x48;
    cpu.r[4] = start; /* Win64 entry alignment, return slot, and home space */
    cpu.r[1] = seed;
    cpu.r[2] = mode;
    runtime.stack = (uintptr_t)stack;
    runtime.call_slot = start - 40 - 8;
    runtime.report = report;
    runtime.import_abi = mode == 6 ? IMPORT_MISSING : mode == 7 ? IMPORT_UNSUPPORTED : IMPORT_U32_U32;
    runtime.status = 0;
#ifndef _WIN32
    if (_setjmp(trap_target)) {
        status = TRAP;
        goto cleanup;
    }
#endif
    entry(&cpu);
    if (cpu.r[4] != start + 8 || stack[0] != STACK_GUARD ||
        stack[STACK_BYTES / 8 - 1] != STACK_GUARD || cpu.r[0] > UINT32_MAX) {
        status = TRAP;
        goto cleanup;
    }
    status = runtime.status;
    if (!status) report->output = (u32)cpu.r[0];
cleanup:
    IMG = NULL;
    runtime.report = NULL;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
