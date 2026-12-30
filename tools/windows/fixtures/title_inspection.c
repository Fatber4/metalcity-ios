/* Included in the pinned RT_MULTI host to reuse its registry and lookup. */
#include "TitleInspectionABI.h"
#ifdef TITLE_CHECKED_RUNTIME
#include "title_boundary_scope.h"
#include "title_boundary_stack.h"
#endif
#if __has_include(<unistd.h>)
# include <unistd.h>
#else
/* The bounded Darwin sysroot does not provide unistd.h. Darwin pid_t is int. */
extern int getpid(void);
#endif
/* Darwin libSystem. The pinned minimal sysroot omits this declaration. */
extern void arc4random_buf(void *buffer, size_t length);

typedef struct { u32 rva, size, flags; } TitleSection;
typedef struct { u32 slot, target; } TitleFixup;
typedef struct { u32 slot, kind, dependencyRVA, providerIndex; u64 original; } TitleImport;
typedef struct { u32 rva, offset, width; } TitleRawRange;
typedef struct { u32 owner, pad; } TitleResumePoint;
typedef struct {
    u32 dependencies, allowed, templateRVA, templateBytes, zeroBytes, alignment, indexRVA, callbackCount;
    const u32 *callbacks;
} TitleGroupPlan;
typedef struct TitleImage TitleImage;
#define TITLE_MODULE_SERVICES

static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden);
static u8 *title_active_teb(const Cpu *cpu);
static u64 title_registered_pc_base(u64 pc);
static const TitleImage *title_image_at(unsigned index);
static u64 title_monotonic_ns(void);
static u64 title_realtime_ns(void);
static u32 title_process_id(void);
static void *title_host_allocate(u32 bytes);
static void title_host_release(void *pointer);
#ifdef TITLE_CHECKED_RUNTIME
static int title_module_dynamic_available(u64 base);
#endif
#include "title_system_imports.h"

struct TitleImage {
    const RtUnit *unit;
    const u8 *bytes;
    u64 size, preferred;
    u32 headers;
    const TitleSection *sections;
    unsigned sectionCount;
    const TitleFixup *fixups;
    unsigned fixupCount;
    const TitleImport *imports;
    unsigned importCount;
    const u32 *functions;
    unsigned functionCount;
    const u32 *exports;
    unsigned exportCount;
    const char *name;
    const TitleNamedExport *namedExports;
    unsigned namedExportCount;
    u32 runtimeTableRVA, runtimeTableCount;
    u32 liftedEntryRVA;
    int hasTLS;
    const TitleResumePoint *resumePoints;
    unsigned resumeCount;
};

static u8 busy;
static u64 uptime(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }
static u64 title_monotonic_ns(void) { return uptime(); }
static u64 title_realtime_ns(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_REALTIME, &value) || value.tv_sec < 0 ||
        (u64)value.tv_sec > (UINT64_MAX - 1000000000ull) / 1000000000ull) return UINT64_MAX;
    return (u64)value.tv_sec * 1000000000ull + (u64)value.tv_nsec;
}
static u32 title_process_id(void) { return (u32)getpid(); }
static void title_debug_emit(const char *text) { fprintf(stderr, "Guest debug: %s\n", text); }
#ifndef _WIN32
extern int nanosleep(const struct timespec *, struct timespec *);
#endif
static void title_sync_pause(void) {
#ifdef _WIN32
    Sleep(1);
#else
    const struct timespec interval = {0, 1000000};
    (void)nanosleep(&interval, NULL);
#endif
}
static void *title_host_allocate(u32 bytes) { return malloc(bytes); }
static void title_host_release(void *pointer) { free(pointer); }

static _Thread_local u8 *title_session_teb;
static _Thread_local TitleThreadContext *title_session_context;
static _Thread_local const TitleImage *const *title_group_images;
static _Thread_local unsigned title_group_count;
static _Thread_local u32 title_group_callable;

#ifdef _WIN32
static _Thread_local int title_trace_import_access;
static void title_trace_validate_import_access(u64 address, u32 width);
#endif

#ifdef TITLE_CHECKED_RUNTIME
static int title_module_dynamic_available(u64 base) {
    if (!title_group_images) return 1;
    for (unsigned i = 0; i < title_group_count; ++i)
        if ((u64)images[i].base == base) return (title_group_callable & (1u << i)) != 0;
    return 0;
}
#endif

static u8 *title_active_teb(const Cpu *cpu) {
    return title_session_teb == tl_gs && cpu->gs_base == (u64)tl_gs ? title_session_teb : NULL;
}

static TitleThreadContext *title_active_crt_context(const Cpu *cpu) {
    return title_active_teb(cpu) ? title_session_context : NULL;
}

static u64 title_registered_pc_base(u64 pc) {
    for (unsigned i = 0, count = images_n(); i < count; ++i) {
        u64 base = (u64)images[i].base;
        if (pc >= base && pc - base < images[i].size) return base;
    }
    return 0;
}

#include "title_image.h"

static int in_section(const TitleImage *image, u64 rva, u32 width, u32 required, u32 forbidden) {
    for (unsigned i = 0; i < image->sectionCount; ++i) {
        const TitleSection *section = &image->sections[i];
        if ((section->flags & required) != required || (section->flags & forbidden)) continue;
        if (rva >= section->rva && width <= section->size && rva - section->rva <= section->size - width)
            return 1;
    }
    return 0;
}

#if TITLE_PROCESS_ENABLED
#include "title_process_image.h"
#endif

static int in_registered_image(const TitleImage *image, u64 ptr, u32 width, u32 required, u32 forbidden) {
    u64 base = (u64)*image->unit->img;
    if (!base || ptr < base) return 0;
    u64 rva = ptr - base;
    if (required == 0x40000000u && !(forbidden & 0x40000000u) &&
        rva < image->headers && width <= image->headers - rva) return 1;
    return in_section(image, rva, width, required, forbidden);
}

static int title_xmem_image_region(u64 address, TitleXMemInformation *info) {
    if (tl_lo && tl_hi && address >= (u64)tl_lo && address < (u64)tl_hi) {
        title_xmem_region(info, (u64)tl_lo, (u64)tl_lo, (u64)tl_hi - (u64)tl_lo, 4);
        return 1;
    }
    for (unsigned i = 0; i < images_n(); ++i) {
        const TitleImage *image = title_image_at(i);
        if (!image) continue;
        u64 base = (u64)*image->unit->img;
        if (!base || address < base || address - base >= image->size) continue;
        u64 rva = address - base;
        if (rva < image->headers) {
            title_xmem_region(info, base, base, image->headers, 2);
            return 1;
        }
        for (unsigned j = 0; j < image->sectionCount; ++j) {
            const TitleSection *section = &image->sections[j];
            if (rva < section->rva || rva - section->rva >= section->size) continue;
            u32 protection = section->flags & 0x20000000u ?
                (section->flags & 0x80000000u ? 0x40 : section->flags & 0x40000000u ? 0x20 : 0x10) :
                (section->flags & 0x80000000u ? 4 : section->flags & 0x40000000u ? 2 : 1);
            title_xmem_region(info, base + section->rva, base, section->size, protection);
            return 1;
        }
    }
    return 0;
}

#ifdef TITLE_CHECKED_RUNTIME
static u64 title_stack_low(void) { return (u64)tl_lo; }
static u64 title_stack_high(void) { return (u64)tl_hi; }

typedef struct { u32 begin, end, unwind; } TitleRuntimeFunction;
typedef struct { u64 handler, handlerData, frame; } TitleFrameResult;
extern int32_t metalcity_virtual_unwind(u32, const u8 *, u32, u32,
                                      const TitleRuntimeFunction *, const u64 *, u32,
                                      void *, TitleFrameResult *);

static int title_overlaps(u64 a, u32 aBytes, u64 b, u32 bBytes) {
    return a <= b ? b - a < aBytes : a - b < bBytes;
}

static int title_unwind_frame(Cpu *cpu) {
    if (!title_active_teb(cpu) || !title_boundary_active) return 0;
    u64 base = cpu->r[2], pc = cpu->r[8], function = cpu->r[9];
    u64 context, handlerData, frame, pointers;
    u64 low = title_stack_low(), high = title_stack_high();
    if (!low || high <= low || low % 8 || high % 8 || (high - low) / 8 > UINT32_MAX ||
        !title_win64_stack_argument(cpu, 4, low, high, &context) ||
        !title_win64_stack_argument(cpu, 5, low, high, &handlerData) ||
        !title_win64_stack_argument(cpu, 6, low, high, &frame) ||
        !title_win64_stack_argument(cpu, 7, low, high, &pointers) || pointers)
        return 0;
    u8 *record = title_guest_output(context, TITLE_CONTEXT_BYTES, 16);
    u8 *dataOutput = title_guest_output(handlerData, 8, 8);
    u8 *frameOutput = title_guest_output(frame, 8, 8);
    if (!record || !dataOutput || !frameOutput ||
        !title_access(context, TITLE_CONTEXT_BYTES, 0x40000000, 0x20000000) ||
        title_overlaps(context, TITLE_CONTEXT_BYTES, handlerData, 8) ||
        title_overlaps(context, TITLE_CONTEXT_BYTES, frame, 8) ||
        title_overlaps(handlerData, 8, frame, 8)) return 0;
    const TitleImage *image = NULL;
    for (unsigned i = 0; i < images_n(); ++i) {
        if (base == (u64)images[i].base) image = title_image_at(i);
    }
    if (!image || image->size > UINT32_MAX || pc < base ||
        !in_section(image, pc - base, 1, 0x20000000, 0x80000000)) return 0;
    u64 table = base + image->runtimeTableRVA;
    if (function < table || (function - table) % 12 ||
        (function - table) / 12 >= image->runtimeTableCount) return 0;
    const u8 *entry = image->bytes + (function - base);
    TitleRuntimeFunction runtimeFunction = {ld32(entry), ld32(entry + 4), ld32(entry + 8)};
    _Alignas(16) u8 candidate[TITLE_CONTEXT_BYTES];
    memcpy(candidate, record, sizeof candidate);
    TitleFrameResult result;
    /* Walk over the immutable file image. Rebase handler outputs to the
     * session mapping. AMD64 return addresses come from the owned stack. */
    if (!metalcity_virtual_unwind((u32)cpu->r[1], image->bytes, (u32)image->size,
                                  (u32)(pc - base), &runtimeFunction, (const u64 *)low,
                                  (u32)((high - low) / 8), candidate, &result)) return 0;
    u64 rip = ld64(candidate + TITLE_CONTEXT_RIP);
    if (!title_guest_range(rip, 1, 0x20000000, 0x80000000) ||
        result.frame < low || result.frame >= high) return 0;
    if (result.handler &&
        (result.handler < (u64)image->bytes || result.handlerData < (u64)image->bytes ||
         !in_section(image, result.handler - (u64)image->bytes, 1, 0x20000000, 0x80000000) ||
         !in_section(image, result.handlerData - (u64)image->bytes, 1, 0x40000000, 0xa0000000)))
        return 0;
    memcpy(record, candidate, sizeof candidate);
    st64(dataOutput, result.handler ? base + (result.handlerData - (u64)image->bytes) : 0);
    st64(frameOutput, result.frame);
    cpu->r[0] = result.handler ? base + (result.handler - (u64)image->bytes) : 0;
    return 1;
}

static void title_virtual_unwind_import(Cpu *cpu) {
    if (!title_unwind_frame(cpu)) rt_trap("invalid or unsupported guest virtual unwind");
}
#endif

static int title_in_storage(u64 ptr, u32 width, const void *storage, size_t size) {
    u64 base = (u64)storage;
    return ptr >= base && ptr - base < size && width <= size - (ptr - base);
}

static int title_resume_point(u64 owner, u64 target) {
    for (unsigned index = 0; index < images_n(); ++index) {
        const TitleImage *image = title_image_at(index);
        u64 base = (u64)images[index].base;
        if (!image || owner < base || target < base || target - base >= image->size) continue;
        for (unsigned i = 0; i < image->resumeCount; ++i) {
            const TitleResumePoint *point = &image->resumePoints[i];
            if (point->owner == owner - base && point->pad == target - base) return 1;
        }
    }
    return 0;
}

#ifdef TITLE_CHECKED_RUNTIME
#include "title_tls_session.h"
static _Thread_local TitleTlsThread *title_session_tls;
#include "title_seh.h"
#endif

static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden) {
#if defined(_WIN32) && TITLE_PROCESS_ENABLED
    if (title_trace_import_access && title_boundary_active) title_trace_validate_import_access(ptr, width);
#endif
    if (title_session_teb && title_session_teb == tl_gs &&
        title_root_access(ptr, width, required, forbidden)) return 1;
    if (title_process_state && title_session_teb && title_session_teb == tl_gs &&
        !(required & ~0x40000000u) && !(forbidden & 0x40000000u) &&
        (title_in_storage(ptr, width, title_process_state->peb, sizeof title_process_state->peb) ||
         title_in_storage(ptr, width, title_process_state->command, title_process_state->imageLength + 3) ||
         title_in_storage(ptr, width, title_process_state->commandWide, 2 * (title_process_state->imageLength + 3))))
        return 1;
    if (title_session_context && title_session_teb == tl_gs &&
        !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u) &&
        title_in_storage(ptr, width, &title_session_context->crtErrno, sizeof(u32))) return 1;
    if (title_session_context && title_session_teb && title_session_teb == tl_gs &&
        required == 0x40000000u && !(forbidden & 0x40000000u) &&
        title_in_storage(ptr, width, title_session_context->crtMessage, sizeof title_session_context->crtMessage))
        return 1;
    if (title_session_teb && title_session_teb == tl_gs &&
        required == 0x40000000u && !(forbidden & 0x40000000u) &&
        title_in_storage(ptr, width, &title_locale_values, sizeof title_locale_values)) return 1;
#ifdef TITLE_CHECKED_RUNTIME
    if (title_session_tls && title_session_teb && title_session_teb == tl_gs &&
        title_tls_access(title_session_tls, ptr, width, required, forbidden)) return 1;
    if (title_session_teb && title_session_teb == tl_gs &&
        !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u) &&
        title_seh_storage(ptr, width)) return 1;
#endif
    if (title_session_teb && title_session_teb == tl_gs &&
        !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u) &&
        title_in_storage(ptr, width, &title_narrow_arguments, sizeof title_narrow_arguments)) return 1;
    if (title_session_teb && title_session_teb == tl_gs && title_narrow_environment.initialized &&
        !(required & ~0xc0000000u) && !(forbidden & 0x40000000u)) {
        u64 initial = (u64)title_narrow_environment.initial;
        u64 current = (u64)&title_narrow_environment.current;
        if (!(required & 0x80000000u) && ptr >= initial && ptr - initial < sizeof(u64) &&
            width <= sizeof(u64) - (ptr - initial)) return 1;
        if (!(forbidden & 0x80000000u) && ptr >= current && ptr - current < sizeof(u64) &&
            width <= sizeof(u64) - (ptr - current)) return 1;
    }
    if (title_session_teb && title_session_teb == tl_gs && tl_lo && tl_hi &&
        !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u) &&
        ptr >= (u64)tl_lo && ptr < (u64)tl_hi && width <= (u64)tl_hi - ptr) return 1;
    if (title_group_images) {
        for (unsigned i = 0; i < images_n(); ++i)
            if (in_registered_image(title_group_images[i], ptr, width, required, forbidden)) return 1;
        return 0;
    }
#if TITLE_HAS_DEPENDENCY
    if (in_registered_image(&dependency_image, ptr, width, required, forbidden)) return 1;
#endif
    return in_registered_image(&primary_image, ptr, width, required, forbidden) ||
           in_registered_image(&seh_image, ptr, width, required, forbidden);
}

static u32 title_module_references[TITLE_MODULE_LIMIT];
/* The supervisor reserves these before starting a host worker and releases
 * them only after a join. Guest loader references are independent. */
static u32 title_worker_image_pins[TITLE_MODULE_LIMIT];

#ifdef TITLE_CHECKED_RUNTIME
#include "title_memory_guard.h"
#endif

#if defined(_WIN32) && TITLE_PROCESS_ENABLED
/* The trace can inspect an initializer with unbound imports. Stop before a
 * lifted load or store can consume any part of an unresolved IAT slot. */
static void title_trace_validate_import_access(u64 address, u32 width) {
    if (!width || (u64)(width - 1) > UINT64_MAX - address) return;
    for (unsigned i = 0; i < title_group_count; ++i) {
        u64 base = (u64)images[i].base;
        if (address < base || address - base >= images[i].size) continue;
        const TitleImage *image = title_group_images[i];
        u64 first = address - base, last = first + width - 1;
        for (unsigned j = 0; j < image->importCount; ++j) {
            const TitleImport *slot = &image->imports[j];
            if (slot->kind != TITLE_IMPORT_UNSUPPORTED || slot->dependencyRVA ||
                first > (u64)slot->slot + 7 || last < slot->slot) continue;
            title_memory.address = slot->slot;
            title_memory.width = width;
            title_boundary_stop(METALCITY_BOUNDARY_UNRESOLVED_IMPORT, i + 1);
        }
        break;
    }
}
#endif

static const TitleImage *title_image_at(unsigned index) {
    if (index >= images_n()) return NULL;
    if (title_group_images) return index < title_group_count ? title_group_images[index] : NULL;
    if (index == 0) return &primary_image;
#if TITLE_HAS_DEPENDENCY
    if (index == 1) return &dependency_image;
#endif
    if (index == 1 + TITLE_HAS_DEPENDENCY) return &seh_image;
    return NULL;
}

static int title_module_retain(unsigned index, u64 base) {
    TitleModule module;
    if (index >= sizeof title_module_references / sizeof *title_module_references ||
        !title_module_at(index, &module) || module.base != base) return 0;
    u32 count = __atomic_load_n(&title_module_references[index], __ATOMIC_RELAXED);
    do {
        if (count == UINT32_MAX) return 0;
    } while (!__atomic_compare_exchange_n(&title_module_references[index], &count,
                                          count + 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED));
    return 1;
}

static int title_module_release(unsigned index, u64 base) {
    TitleModule module;
    if (index >= TITLE_MODULE_LIMIT || !title_module_at(index, &module) || module.base != base) return 0;
    u32 count = __atomic_load_n(&title_module_references[index], __ATOMIC_RELAXED);
    do {
        if (!count) return 0;
    } while (!__atomic_compare_exchange_n(&title_module_references[index], &count,
                                          count - 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED));
    return 1;
}

static int title_module_at(unsigned index, TitleModule *module) {
    const TitleImage *image = title_image_at(index);
    if (!image || images[index].base != *image->unit->img) return 0;
    *module = (TitleModule){image->name, image->namedExports, image->namedExportCount,
                            (u64)images[index].base, image->runtimeTableRVA, image->runtimeTableCount,
                            image->liftedEntryRVA, image->hasTLS};
    return 1;
}

static u64 title_export_address(const TitleModule *module, u32 rva) {
    for (unsigned i = 0; i < images_n(); ++i) {
        const TitleImage *image = title_image_at(i);
        const RtImg *mapped = &images[i];
        if (!image || (u64)mapped->base != module->base || mapped->base != *image->unit->img)
            continue;
        if (in_section(image, rva, 1, 0x20000000, 0x80000000)) {
            const RtEntry *entry = lookup(mapped, rva);
            return entry && !entry->pad ? module->base + rva : 0;
        }
        return in_section(image, rva, 1, 0x40000000, 0x20000000) ? module->base + rva : 0;
    }
    return 0;
}

static int title_callback_available(const Cpu *cpu, u64 address) {
    if (!title_active_teb(cpu) || rt_cur != cpu || !tl_lo || !tl_hi ||
        cpu->r[4] >= (u64)tl_hi || cpu->r[4] < (u64)tl_lo ||
        cpu->r[4] - (u64)tl_lo < 0x1300u)
        return 0;
    u64 base = title_registered_pc_base(address);
    if (!base) return 0;
    for (unsigned i = 0; i < images_n(); ++i) {
        if ((u64)images[i].base != base) continue;
        u32 rva = (u32)(address - base);
        const TitleImage *image = title_image_at(i);
        if (!image || !in_section(image, rva, 1, 0x20000000, 0x80000000)) return 0;
        const RtEntry *entry = lookup(&images[i], rva);
        return entry && !entry->pad;
    }
    return 0;
}

static u32 title_call_initializer(u64 address) {
    return (u32)rt_call_guest(address, NULL, 0, 0, NULL);
}

static u32 title_call_new_handler(u64 address, u64 bytes) {
#ifdef TITLE_CHECKED_RUNTIME
    if (!title_module_dynamic_available(title_registered_pc_base(address))) {
        rt_trap("CRT new handler module is not initialized");
        return 0;
    }
#endif
    return (u32)rt_call_guest(address, &bytes, 1, 0, NULL);
}

static void title_call_invalid_parameter(u64 address, const u64 *arguments) {
#ifdef TITLE_CHECKED_RUNTIME
    if (!title_module_dynamic_available(title_registered_pc_base(address))) {
        rt_trap("invalid-parameter handler module is not initialized");
        return;
    }
#endif
    (void)rt_call_guest(address, arguments, 5, 0, NULL);
}

static void title_crt_fast_fail(Cpu *cpu, u32 status) {
#ifdef TITLE_CHECKED_RUNTIME
    if (title_active_teb(cpu)) title_boundary_stop(METALCITY_BOUNDARY_TERMINATED, status);
#endif
    rt_trap("invalid CRT parameter outside a supervised execution scope");
}

static void title_call_fls_callback(u64 target, u64 value) {
    (void)rt_call_guest(target, &value, 1, 0, NULL);
}

static u32 title_call_exception_filter(u64 target, u64 pointers) {
    return (u32)rt_call_guest(target, &pointers, 1, 0, NULL);
}

static pthread_mutex_t title_critical_mutexes[TITLE_CS_LIMIT];

static int title_critical_host_init(unsigned index) { return !pthread_mutex_init(&title_critical_mutexes[index], NULL); }
static int title_critical_host_enter(unsigned index) { return !pthread_mutex_lock(&title_critical_mutexes[index]); }
static int title_critical_host_try(unsigned index) { return !pthread_mutex_trylock(&title_critical_mutexes[index]); }
static void title_critical_host_leave(unsigned index) { pthread_mutex_unlock(&title_critical_mutexes[index]); }
static void title_critical_host_destroy(unsigned index) { pthread_mutex_destroy(&title_critical_mutexes[index]); }

#include "title_dispatch_validation.h"

static int title_code_rva(const void *context, u32 rva) {
    return in_section((const TitleImage *)context, rva, 1, 0x20000000, 0x80000000);
}

static int register_image(const TitleImage *image, unsigned index, u8 **buffer, MetalCityTitleInspection *report,
                          uint64_t *guestBase) {
    int valid = title_dispatch_valid(image->unit, image->functions, image->functionCount, title_code_rva, image);
    if (!valid || *image->unit->img) return 0;
    u64 start = uptime();
    /* PE section gaps and BSS start zero without eagerly dirtying every page. */
    u8 *backing = *buffer = image->bytes ? malloc(image->size) : calloc(1, image->size);
    if (!backing || (u64)backing > UINT64_MAX - image->size || (u64)backing == image->preferred) return 0;
    if (images_n() != index) return 0;
    for (unsigned i = 0; i < index; ++i) {
        u64 base = (u64)images[i].base;
        if ((u64)backing < base + images[i].size && base < (u64)backing + image->size) return 0;
    }
    if (image->bytes) memcpy(backing, image->bytes, image->size);
#if TITLE_PROCESS_ENABLED
    else if (!title_process_map(image, backing)) return 0;
#else
    else return 0;
#endif
    rt_image_add(backing, image->size, image->unit);
    if (images_n() != index + 1 || *image->unit->img != backing) return 0;
    *guestBase = (u64)backing;
    report->imageBytes = image->size;
    report->registered = 1;
    report->registrationNs = uptime() - start;

    start = uptime();
#if TITLE_PROCESS_ENABLED
    if (!image->bytes && !title_process_relocate(image, backing, &report->relocations)) return 0;
#endif
    for (unsigned i = 0; i < image->fixupCount; ++i) {
        const TitleFixup *fixup = &image->fixups[i];
        if (!in_section(image, fixup->slot, 8, 0, 0) || !in_section(image, fixup->target, 1, 0, 0) ||
            ld64(backing + fixup->slot) != image->preferred + fixup->target) return 0;
        st64(backing + fixup->slot, (u64)(backing + fixup->target));
        if (ld64(backing + fixup->slot) != (u64)(backing + fixup->target)) return 0;
        ++report->relocations;
    }
    report->relocationNs = uptime() - start;

    start = uptime();
    for (unsigned i = 0; i < image->functionCount; ++i) {
        const RtEntry *entry = lookup(&images[index], image->functions[i]);
        if (!entry || entry->pad) return 0;
        ++report->functions;
    }
    if (image->liftedEntryRVA) {
        const RtEntry *entry = lookup(&images[index], image->liftedEntryRVA);
        if (!entry || entry->pad ||
            !in_section(image, image->liftedEntryRVA, 1, 0x20000000, 0x80000000)) return 0;
    }
    for (unsigned i = 0; i < image->exportCount; ++i) {
        const RtEntry *entry = lookup(&images[index], image->exports[i]);
        if (entry && !entry->pad) ++report->exportsMapped;
    }
    report->mappingNs = uptime() - start;
    return report->exportsMapped == image->exportCount;
}

static int inspect_imports(const TitleImage *image, MetalCityTitleInspection *report) {
    u8 *backing = *image->unit->img;
    u64 start = uptime();
    for (unsigned i = 0; i < image->importCount; ++i) {
        const TitleImport *import = &image->imports[i];
        u32 slot = import->slot;
        if (slot % 8 || !in_section(image, slot, 8, 0, 0x20000000) ||
            ld64(backing + slot) != import->original || import->kind >= TITLE_IMPORT_LIMIT ||
            (import->kind != TITLE_IMPORT_UNSUPPORTED && import->dependencyRVA)) return 0;
        for (unsigned j = 0; j < i; ++j)
            if (slot == image->imports[j].slot) return 0;
        report->supported += import->kind != TITLE_IMPORT_UNSUPPORTED || import->dependencyRVA != 0;
        ++report->imports;
    }
    report->importNs = uptime() - start;
    return 1;
}

static u64 host_token(u32 kind) {
    RtImport entry = {.name = title_import_adapters[kind].name, .raw = title_import_adapters[kind].handler};
    unsigned index = n_imps;
    if (index >= MAX_IMPORTS) return 0;
    u64 token = rt_import_bind(&entry);
    const char *name = rt_import_name(token);
    if (token != (u64)(imp_area + (size_t)index * 16) || n_imps != index + 1 ||
        !name || strcmp(name, entry.name) || imps[index].raw != entry.raw) return 0;
    return token;
}

static u64 title_root_token(u32 kind) { return host_token(kind); }

static u64 dependency_address(const RtImg *mapped, const TitleImport *import) {
    u32 rva = import->dependencyRVA;
    if (title_group_images) {
        if (!import->providerIndex || import->providerIndex > title_group_count) return 0;
        unsigned index = import->providerIndex - 1;
        TitleModule provider;
        if (!title_module_at(index, &provider)) return 0;
        for (unsigned i = 0; i < provider.exportCount; ++i)
            if (provider.exports[i].rva == rva) return title_export_address(&provider, rva);
        return 0;
    }
#if TITLE_HAS_DEPENDENCY
    if (images_n() == 2 && mapped == &images[1] && mapped->base == *dependency_image.unit->img &&
        rva < mapped->size && in_section(&dependency_image, rva, 1, 0x20000000, 0x80000000)) {
        int exported = 0;
        for (unsigned i = 0; i < dependency_image.exportCount; ++i)
            if (dependency_image.exports[i] == rva) exported = 1;
        if (!exported) return 0;
        const RtEntry *entry = lookup(mapped, rva);
        if (entry && !entry->pad) return (u64)(mapped->base + rva);
    }
#else
    (void)mapped;
    (void)rva;
#endif
    return 0;
}

static int bind_imports(const TitleImage *image, const RtImg *dependency, MetalCityTitleInspection *report,
                        u32 *crossBindings) {
    u8 *backing = *image->unit->img;
    u64 start = uptime();
    for (unsigned i = 0; i < image->importCount; ++i) {
        const TitleImport *import = &image->imports[i];
        if (!import->dependencyRVA && import->kind == TITLE_IMPORT_UNSUPPORTED) continue;
        u64 address = import->dependencyRVA ? dependency_address(dependency, import)
                                          : host_token(import->kind);
        if (!address) return 0;
        u8 *slot = backing + import->slot;
        st64(slot, address);
        if (ld64(slot) != address) return 0;
        ++report->bound;
        if (import->dependencyRVA) ++*crossBindings;
    }
    report->bindingNs = uptime() - start;
    return 1;
}

static int verify_bound_slots(const TitleImage *image, const RtImg *dependency,
                              MetalCityTitleInspection *report, unsigned *verifiedTokens) {
    const u8 *backing = *image->unit->img;
    for (unsigned i = 0; i < image->importCount; ++i) {
        const TitleImport *import = &image->imports[i];
        u64 address = ld64(backing + import->slot);
        if (import->dependencyRVA) {
            if (address != dependency_address(dependency, import)) return 0;
        } else if (import->kind != TITLE_IMPORT_UNSUPPORTED) {
            unsigned index = *verifiedTokens;
            if (index >= n_imps || address != (u64)(imp_area + (size_t)index * 16)) return 0;
            const char *name = rt_import_name(address);
            if (!name || strcmp(name, title_import_adapters[import->kind].name) ||
                imps[index].raw != title_import_adapters[import->kind].handler) return 0;
            ++*verifiedTokens;
        } else if (address != import->original) return 0;
    }
    return report->supported == report->bound;
}

static void reset_guest_services(void) {
#ifdef TITLE_CHECKED_RUNTIME
    title_seh_reset();
#endif
    title_thread_notices_reset();
    title_crt_exit_reset();
    title_new_reset();
    title_invalid_parameter_handler = 0;
    title_root_reset();
    title_sync_reset();
    title_event_reset();
    title_exception_filters_reset();
    title_narrow_arguments_reset();
    title_narrow_environment_reset();
    memset(title_module_references, 0, sizeof title_module_references);
    title_fls_reset();
    title_critical_reset();
    title_locale_reset();
    title_heap_clear();
}

static void clear_registry(void) {
    reset_guest_services();
    title_pointer_cookie_set(0);
    for (unsigned i = 0; i < n_imps; ++i) {
        free((void *)imps[i].name);
        memset(&imps[i], 0, sizeof imps[i]);
    }
    __atomic_store_n(&n_imps, 0, __ATOMIC_RELEASE);
    for (unsigned i = 0, count = images_n(); i < count; ++i) {
        const TitleImage *image = title_image_at(i);
        if (image) *image->unit->img = NULL;
        free(images[i].hash);
        memset(&images[i], 0, sizeof images[i]);
    }
    *primary_image.unit->img = NULL;
    *seh_image.unit->img = NULL;
#if TITLE_HAS_DEPENDENCY
    *dependency_image.unit->img = NULL;
#endif
    __atomic_store_n(&n_images, 0, __ATOMIC_RELEASE);
}

#ifdef TITLE_CHECKED_RUNTIME
#include "title_checked_runtime_probe.h"
#include "title_seh_probe.h"
#include "title_worker_session.h"
#include "title_worker_probe.h"
#include "title_real_attach.h"
#if TITLE_GROUP_ENABLED
#include "title_group_runtime.h"
#endif
#endif

static int32_t verify(const char *identity, MetalCityTitleInspection *report, MetalCityTitleInspection *dependency,
                      MetalCityTitlePairDetails *details, MetalCityTitleAttachReport *attach) {
    if (!identity || !report || !dependency || report == dependency || !details ||
        __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    memset(dependency, 0, sizeof *dependency);
    memset(details, 0, sizeof *details);
    if (attach) memset(attach, 0, sizeof *attach);
    TitleThreadContext guest = {0};
    u8 *teb = guest.teb;
    int32_t status = 2;
    u8 *primary_buffer = NULL, *dependency_buffer = NULL, *seh_buffer = NULL;
    const RtImg *dependency_mapping = NULL;
    report->unresolved = primary_image.importCount;
#if TITLE_HAS_DEPENDENCY
    dependency->unresolved = dependency_image.importCount;
#endif
    if (strcmp(identity, title_identity) || images_n() || n_imps || tl_gs || tl_lo || tl_hi || title_session_teb ||
        *primary_image.unit->img) goto done;
#if TITLE_HAS_DEPENDENCY
    if (*dependency_image.unit->img) goto done;
#endif
    title_teb_initialize(teb, title_process_id(), 1);
    title_session_teb = teb;
    title_session_context = &guest;
    u64 cookie = 0;
    while (!cookie) arc4random_buf(&cookie, sizeof cookie);
    title_pointer_cookie_set(cookie);
    rt_thread_init(teb, NULL, NULL);
    if (!register_image(&primary_image, 0, &primary_buffer, report, &details->primaryGuestBase)) {
        status = 3;
        goto cleanup;
    }
#if TITLE_HAS_DEPENDENCY
    if (!register_image(&dependency_image, 1, &dependency_buffer, dependency, &details->dependencyGuestBase)) {
        status = 4;
        goto cleanup;
    }
    dependency_mapping = &images[1];
    if (!inspect_imports(&dependency_image, dependency) ||
        !bind_imports(&dependency_image, NULL, dependency, &details->dependencyCrossBindings)) {
        ++dependency->invalidBindings;
        status = 5;
        goto cleanup;
    }
#endif
    if (!inspect_imports(&primary_image, report) ||
        !bind_imports(&primary_image, dependency_mapping, report, &details->primaryCrossBindings)) {
        ++report->invalidBindings;
        status = 6;
        goto cleanup;
    }
    unsigned verifiedTokens = 0;
#if TITLE_HAS_DEPENDENCY
    if (!verify_bound_slots(&dependency_image, NULL, dependency, &verifiedTokens)) {
        ++dependency->invalidBindings;
        status = 7;
        goto cleanup;
    }
#endif
    if (!verify_bound_slots(&primary_image, dependency_mapping, report, &verifiedTokens) ||
        verifiedTokens != n_imps) {
        ++report->invalidBindings;
        status = 8;
        goto cleanup;
    }
    report->unresolved -= report->bound;
    dependency->unresolved -= dependency->bound;
#ifdef TITLE_CHECKED_RUNTIME
    if (!title_check_runtime_adapters(&guest)) {
        status = 9;
        goto cleanup;
    }
    int seh = title_check_seh_fixture(&guest, &seh_buffer);
    if (seh != 1) {
        status = 10 + seh;
        goto cleanup;
    }
    int memory = title_check_memory_fixture(&guest);
    if (memory) {
        status = 30 + memory;
        goto cleanup;
    }
    if (!title_check_tls_fixture(&guest)) {
        status = 40;
        goto cleanup;
    }
    int workers = title_check_workers(&guest);
    if (workers) {
        status = 40 + workers;
        goto cleanup;
    }
#if TITLE_HAS_DEPENDENCY && TITLE_ATTACH_ELIGIBLE
    if (attach && report->bound == report->imports && dependency->bound == dependency->imports) {
        while (n_imps > verifiedTokens) {
            --n_imps;
            free((void *)imps[n_imps].name);
            memset(&imps[n_imps], 0, sizeof imps[n_imps]);
        }
        unsigned fixtureIndex = 1 + TITLE_HAS_DEPENDENCY;
        free(images[fixtureIndex].hash);
        memset(&images[fixtureIndex], 0, sizeof images[fixtureIndex]);
        *seh_image.unit->img = NULL;
        __atomic_store_n(&n_images, fixtureIndex, __ATOMIC_RELEASE);
        free(seh_buffer);
        seh_buffer = NULL;
        title_run_real_attach(&guest, attach);
    }
#endif
#endif
    status = 0;
cleanup:
    if (attach) {
        for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i)
            attach->releasedAllocations += title_heap[i].pointer != NULL;
        attach->releasedSlots = title_guest_slots();
    }
    clear_registry();
    if (attach) {
        for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i)
            attach->liveAllocations += title_heap[i].pointer != NULL;
        attach->liveSlots = title_guest_slots();
    }
    rt_thread_init(NULL, NULL, NULL);
    title_session_teb = NULL;
    title_session_context = NULL;
    memset(&guest, 0, sizeof guest);
    free(dependency_buffer);
    free(primary_buffer);
    free(seh_buffer);
done:
    if (status) {
        report->bound = dependency->bound = 0;
        report->unresolved = primary_image.importCount;
#if TITLE_HAS_DEPENDENCY
        dependency->unresolved = dependency_image.importCount;
#endif
        details->primaryCrossBindings = details->dependencyCrossBindings = 0;
    }
    report->liveAllocations = dependency->liveAllocations = images_n() + n_imps;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}

int32_t metalcity_verify_title_imports_v2(const char *identity, MetalCityTitleInspection *report) {
    MetalCityTitleInspection dependency;
    MetalCityTitlePairDetails details;
    return verify(identity, report, &dependency, &details, NULL);
}

#if TITLE_HAS_DEPENDENCY
int32_t metalcity_verify_title_dependency_v1(const char *identity, MetalCityTitleInspection *report,
                                            MetalCityTitleInspection *dependency) {
    MetalCityTitlePairDetails details;
    return verify(identity, report, dependency, &details, NULL);
}

int32_t metalcity_verify_title_dependency_v2(const char *identity, MetalCityTitleInspection *report,
                                            MetalCityTitleInspection *dependency, MetalCityTitlePairDetails *details) {
    return verify(identity, report, dependency, details, NULL);
}

int32_t metalcity_attempt_title_attach_v1(const char *identity, MetalCityTitleInspection *report,
                                         MetalCityTitleInspection *dependency, MetalCityTitlePairDetails *details,
                                         MetalCityTitleAttachReport *attach) {
    if (!attach) return 1;
    return verify(identity, report, dependency, details, attach);
}
#endif
