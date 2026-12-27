/* The iOS build appends this fixture to the pinned RT_MULTI host. All guest
 * requests occur on the calling thread, with no Swift callbacks or I/O. */
#ifdef _WIN32
#include "rt.h"
#endif
#include "title_boundary_scope.h"
#include "title_boundary_image.h"
#include "title_win64_varargs.h"
#include "title_boundary_stack.h"

extern const RtUnit rt_unit;
extern const RtUnit peer_rt_unit;
static _Alignas(16) u8 boundary_image[BOUNDARY_IMAGE_BYTES];
static _Alignas(16) u8 boundary_peer[BOUNDARY_PEER_BYTES];
static _Alignas(16) u8 boundary_stack[16384], boundary_teb[128];
static u8 boundary_busy;

enum { boundary_budget = 256 };

static void boundary_unresolved(Cpu *cpu, u64 address) {
    (void)cpu;
    (void)address;
    title_boundary_stop(METALCITY_BOUNDARY_BAD_TARGET, 0);
}

static u64 boundary_invoke(u64 mode);

static void boundary_process(Cpu *cpu) {
    ++title_boundary_active->result->imports;
    if (!title_boundary_terminate_process(cpu->r[1], (u32)cpu->r[2])) {
        st32(boundary_teb + 0x68, 6);
        cpu->r[0] = 0;
    }
}

static void boundary_abort(Cpu *cpu) {
    (void)cpu;
    ++title_boundary_active->result->imports;
    title_boundary_stop(METALCITY_BOUNDARY_ABORTED, 3);
}

static void boundary_terminate(Cpu *cpu) {
    (void)cpu;
    ++title_boundary_active->result->imports;
    title_boundary_stop(METALCITY_BOUNDARY_CPP_TERMINATED, 3);
}

static void boundary_nested(Cpu *cpu) {
    ++title_boundary_active->result->imports;
    u64 low = (u64)boundary_stack, high = (u64)(boundary_stack + sizeof boundary_stack);
    u64 locale, start, integer, floating, address, value;
    if (!title_win64_stack_argument(cpu, 4, low, high, &locale) || locale ||
        !title_win64_stack_argument(cpu, 5, low, high, &start)) return;
    TitleWin64Arguments arguments = {low, high, start};
    TitleWin64Arguments invalid = {low, high, high - 4};
    if (title_win64_next_argument(&invalid, &value) ||
        !title_win64_next_argument(&arguments, &integer) || integer != (u64)-7 ||
        !title_win64_next_argument(&arguments, &floating) || floating != 0x4004000000000000ull ||
        !title_win64_next_argument(&arguments, &address) ||
        !title_win64_load_argument(address, low, high, &value) || value != 33) return;
    cpu->r[0] = boundary_invoke(1);
}

static void (*const boundary_handlers[])(Cpu *) = {
    boundary_process, boundary_abort, boundary_terminate, boundary_nested
};
static const u32 boundary_slots[] = {
    BOUNDARY_TERMINATEPROCESS_IAT, BOUNDARY_ABORT_IAT,
    BOUNDARY_TERMINATE_IAT, BOUNDARY_NESTED_GUEST_IAT
};

#ifdef _WIN32
/* Windows supplies a minimal driver for the exact same lifted C and
 * scope. iOS tests the pinned native RT_MULTI dispatch and cleanup. */
void rt_dispatch(Cpu *cpu, u64 target) {
    if (target == (u64)boundary_peer + BOUNDARY_PEER_ENTRY) {
        for (unsigned i = 0; i < *peer_rt_unit.n; ++i) {
            if (peer_rt_unit.tab[i].rva == BOUNDARY_PEER_ENTRY && !peer_rt_unit.tab[i].pad) {
                peer_rt_unit.tab[i].fn(cpu);
                return;
            }
        }
        rt_trap("missing fixture dependency export");
    }
    for (unsigned i = 0; i < sizeof boundary_slots / sizeof *boundary_slots; ++i) {
        if (target != (u64)&boundary_slots[i]) continue;
        boundary_handlers[i](cpu);
        cpu->r[4] += 8;
        return;
    }
    boundary_unresolved(cpu, target);
}

void rt_trap(const char *reason) {
    title_boundary_runtime_trap(reason);
    abort();
}

static u64 boundary_invoke(u64 mode) {
    u64 low = (u64)boundary_stack, high = (u64)(boundary_stack + sizeof boundary_stack);
    if (!title_boundary_stack_fits(low, high, 0, 0, 1))
        title_boundary_stop(METALCITY_BOUNDARY_RUNTIME_TRAP, 0);
    Cpu cpu = {0};
    cpu.gs_base = (u64)boundary_teb;
    cpu.r[1] = mode;
    cpu.r[4] = (u64)(boundary_stack + sizeof boundary_stack - (mode == 1 ? 512 : 8));
    for (unsigned i = 0; i < *rt_unit.n; ++i) {
        if (rt_unit.tab[i].rva == BOUNDARY_ENTRY && !rt_unit.tab[i].pad) {
            rt_unit.tab[i].fn(&cpu);
            return cpu.r[0];
        }
    }
    return UINT64_MAX;
}

static int boundary_register(void) {
    *rt_unit.img = boundary_image;
    *peer_rt_unit.img = boundary_peer;
    for (unsigned i = 0; i < sizeof boundary_slots / sizeof *boundary_slots; ++i)
        st64(boundary_image + boundary_slots[i], (u64)&boundary_slots[i]);
    st64(boundary_image + BOUNDARY_BOUNDARY_TRAP_IAT, (u64)boundary_peer + BOUNDARY_PEER_ENTRY);
    return 1;
}

static u32 boundary_clear(void) {
    *rt_unit.img = NULL;
    *peer_rt_unit.img = NULL;
    return 0;
}
#else
static u64 boundary_invoke(u64 mode) {
    if (!title_boundary_stack_fits((u64)tl_lo, (u64)tl_hi, rt_cur != NULL, rt_cur ? rt_cur->r[4] : 0, 1))
        title_boundary_stop(METALCITY_BOUNDARY_RUNTIME_TRAP, 0);
    return rt_call_guest((u64)boundary_image + BOUNDARY_ENTRY, &mode, 1, 0, NULL);
}

static int boundary_register(void) {
    if (*rt_unit.img || *peer_rt_unit.img || images_n() || n_imps || rt_run || rt_cur || rt_cb_top ||
        rt_frames || tl_gs || tl_lo || tl_hi) return 0;
    rt_image_add(boundary_image, sizeof boundary_image, &rt_unit);
    rt_image_add(boundary_peer, sizeof boundary_peer, &peer_rt_unit);
    rt_thread_init(boundary_teb, boundary_stack, boundary_stack + sizeof boundary_stack);
    rt_set_fallback(boundary_unresolved);
    static const char *names[] = {"TerminateProcess", "abort", "terminate", "nested_guest"};
    for (unsigned i = 0; i < sizeof boundary_slots / sizeof *boundary_slots; ++i) {
        RtImport import = {.name = names[i], .raw = boundary_handlers[i]};
        st64(boundary_image + boundary_slots[i], rt_import_bind(&import));
    }
    st64(boundary_image + BOUNDARY_BOUNDARY_TRAP_IAT, (u64)boundary_peer + BOUNDARY_PEER_ENTRY);
    return 1;
}

static void boundary_restore_thread(void) {
    /* Entry enforces an idle RT_MULTI thread. A C longjmp skips pinned
     * runtime epilogues and leaves these thread-local pointers stale. */
    rt_cur = rt_run = NULL;
    rt_cur_imp = NULL;
    rt_cb_top = NULL;
    rt_frames = NULL;
    rt_from = rt_resume_va = rt_resume_ret_va = 0;
    rt_resume_call = 0;
    rt_mon_at = NULL;
    rt_mon_was = 0;
}

static u32 boundary_clear(void) {
    for (unsigned i = 0; i < images_n(); ++i) free(images[i].hash);
    for (unsigned i = 0; i < n_imps; ++i) free((void *)imps[i].name);
    memset(images, 0, sizeof images);
    memset(imps, 0, sizeof imps);
    n_images = n_imps = n_seen = 0;
    *rt_unit.img = NULL;
    *peer_rt_unit.img = NULL;
    rt_set_fallback(NULL);
    rt_thread_init(NULL, NULL, NULL);
    return images_n() + n_imps;
}
#endif

static u32 boundary_body(void *input) {
    return (u32)boundary_invoke(*(const u64 *)input);
}

static int boundary_check(u64 mode, u32 outcome, u32 status, u32 imports,
                          MetalCityBoundaryCase *result) {
    memset(boundary_stack, 0, sizeof boundary_stack);
    memset(boundary_teb, 0, sizeof boundary_teb);
    if (!title_boundary_run(boundary_body, &mode, boundary_budget, result)) return 0;
#ifndef _WIN32
    boundary_restore_thread();
#endif
    return result->outcome == outcome && result->status == status &&
           result->imports == imports && result->checks &&
           (outcome != METALCITY_BOUNDARY_BUDGET || result->checks == boundary_budget) &&
           (mode != 3 || ld32(boundary_teb + 0x68) == 6);
}

#ifdef _WIN32
__declspec(dllexport)
#endif
int32_t metalcity_title_boundary_run_v2(MetalCityBoundaryReport *report) {
    if (!report || __atomic_test_and_set(&boundary_busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    if (title_boundary_stack_reference() && boundary_register()) {
        report->passed += boundary_check(0, METALCITY_BOUNDARY_RETURNED, 41, 0, &report->returned);
        report->passed += boundary_check(1, METALCITY_BOUNDARY_BUDGET, 0, 0, &report->loop);
        report->passed += boundary_check(2, METALCITY_BOUNDARY_BAD_TARGET, 0, 0, &report->invalidTarget);
        report->passed += boundary_check(3, METALCITY_BOUNDARY_TERMINATED, 42, 2, &report->terminateProcess);
        report->passed += boundary_check(4, METALCITY_BOUNDARY_ABORTED, 3, 1, &report->abortCall);
        report->passed += boundary_check(5, METALCITY_BOUNDARY_CPP_TERMINATED, 3, 1, &report->terminateCall);
        report->passed += boundary_check(6, METALCITY_BOUNDARY_BUDGET, 0, 1, &report->nestedLoop);
        report->passed += boundary_check(7, METALCITY_BOUNDARY_RUNTIME_TRAP,
                                         METALCITY_BOUNDARY_ILLEGAL_INSTRUCTION, 0, &report->runtimeTrap);
        report->passed += boundary_check(0, METALCITY_BOUNDARY_RETURNED, 41, 0, &report->repeated);
        report->liveAllocations = boundary_clear();
        memset(boundary_stack, 0, sizeof boundary_stack);
        memset(boundary_teb, 0, sizeof boundary_teb);
        memset(boundary_image, 0, sizeof boundary_image);
    }
    __atomic_clear(&boundary_busy, __ATOMIC_RELEASE);
    return report->passed == METALCITY_BOUNDARY_CASES && !report->liveAllocations ? 0 : 2;
}
