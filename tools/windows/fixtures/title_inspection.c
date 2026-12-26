/* Included in the pinned RT_MULTI host to reuse its registry and lookup. */
#include "TitleInspectionABI.h"
#if __has_include(<unistd.h>)
# include <unistd.h>
#else
/* The bounded Darwin sysroot does not provide unistd.h. Darwin pid_t is int. */
extern int getpid(void);
#endif

typedef struct { u32 rva, size, flags; } TitleSection;
typedef struct { u32 slot, target; } TitleFixup;
typedef struct { u32 slot, kind, dependencyRVA; } TitleImport;
typedef struct {
    const RtUnit *unit;
    const u8 *bytes;
    u64 size, preferred;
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
} TitleImage;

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
static void *title_host_allocate(u32 bytes) { return malloc(bytes); }
static void title_host_release(void *pointer) { free(pointer); }

static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden);
static u8 *title_session_teb;

static u8 *title_active_teb(const Cpu *cpu) {
    return title_session_teb == tl_gs && cpu->gs_base == (u64)tl_gs ? title_session_teb : NULL;
}

static u64 title_registered_pc_base(u64 pc) {
    for (unsigned i = 0, count = images_n(); i < count; ++i) {
        u64 base = (u64)images[i].base;
        if (pc >= base && pc - base < images[i].size) return base;
    }
    return 0;
}

#include "title_system_imports.h"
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

static int in_registered_image(const TitleImage *image, u64 ptr, u32 width, u32 required, u32 forbidden) {
    u64 base = (u64)*image->unit->img;
    return base && ptr >= base && in_section(image, ptr - base, width, required, forbidden);
}

static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden) {
    if (title_session_teb && title_session_teb == tl_gs && tl_lo && tl_hi &&
        !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u) &&
        ptr >= (u64)tl_lo && ptr < (u64)tl_hi && width <= (u64)tl_hi - ptr) return 1;
#if TITLE_HAS_DEPENDENCY
    if (in_registered_image(&dependency_image, ptr, width, required, forbidden)) return 1;
#endif
    return in_registered_image(&primary_image, ptr, width, required, forbidden);
}

#include "title_dispatch_validation.h"

static int title_code_rva(const void *context, u32 rva) {
    return in_section((const TitleImage *)context, rva, 1, 0x20000000, 0x80000000);
}

static int register_image(const TitleImage *image, unsigned index, u8 **buffer, MetalCityTitleInspection *report,
                          uint64_t *guestBase) {
    int valid = title_dispatch_valid(image->unit, image->functions, image->functionCount, title_code_rva, image);
    if (!valid || *image->unit->img) return 0;
    u64 start = uptime();
    u8 *backing = *buffer = malloc(image->size);
    if (!backing || (u64)backing > UINT64_MAX - image->size || (u64)backing == image->preferred) return 0;
    if (images_n() != index) return 0;
    for (unsigned i = 0; i < index; ++i) {
        u64 base = (u64)images[i].base;
        if ((u64)backing < base + images[i].size && base < (u64)backing + image->size) return 0;
    }
    memcpy(backing, image->bytes, image->size);
    rt_image_add(backing, image->size, image->unit);
    if (images_n() != index + 1 || *image->unit->img != backing) return 0;
    *guestBase = (u64)backing;
    report->imageBytes = image->size;
    report->registered = 1;
    report->registrationNs = uptime() - start;

    start = uptime();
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
            ld64(backing + slot) != ld64(image->bytes + slot) || import->kind >= TITLE_IMPORT_LIMIT ||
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

static u64 dependency_address(const RtImg *mapped, u32 rva) {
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
        u64 address = import->dependencyRVA ? dependency_address(dependency, import->dependencyRVA)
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

static void clear_registry(void) {
    title_heap_clear();
    for (unsigned i = 0; i < n_imps; ++i) {
        free((void *)imps[i].name);
        memset(&imps[i], 0, sizeof imps[i]);
    }
    __atomic_store_n(&n_imps, 0, __ATOMIC_RELEASE);
    for (unsigned i = 0, count = images_n(); i < count; ++i) {
        free(images[i].hash);
        memset(&images[i], 0, sizeof images[i]);
    }
    *primary_image.unit->img = NULL;
#if TITLE_HAS_DEPENDENCY
    *dependency_image.unit->img = NULL;
#endif
    __atomic_store_n(&n_images, 0, __ATOMIC_RELEASE);
}

static int32_t verify(const char *identity, MetalCityTitleInspection *report, MetalCityTitleInspection *dependency,
                      MetalCityTitlePairDetails *details) {
    if (!identity || !report || !dependency || report == dependency || !details ||
        __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    memset(dependency, 0, sizeof *dependency);
    memset(details, 0, sizeof *details);
    _Alignas(16) u8 teb[TITLE_TEB_BYTES];
    int32_t status = 2;
    u8 *primary_buffer = NULL, *dependency_buffer = NULL;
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
    report->unresolved -= report->bound;
    dependency->unresolved -= dependency->bound;
    status = 0;
cleanup:
    clear_registry();
    rt_thread_init(NULL, NULL, NULL);
    title_session_teb = NULL;
    memset(teb, 0, sizeof teb);
    free(dependency_buffer);
    free(primary_buffer);
done:
    if (status) {
        report->bound = dependency->bound = 0;
        details->primaryCrossBindings = details->dependencyCrossBindings = 0;
    }
    report->liveAllocations = dependency->liveAllocations = images_n() + n_imps;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}

int32_t metalcity_verify_title_imports_v2(const char *identity, MetalCityTitleInspection *report) {
    MetalCityTitleInspection dependency;
    MetalCityTitlePairDetails details;
    return verify(identity, report, &dependency, &details);
}

#if TITLE_HAS_DEPENDENCY
int32_t metalcity_verify_title_dependency_v1(const char *identity, MetalCityTitleInspection *report,
                                            MetalCityTitleInspection *dependency) {
    MetalCityTitlePairDetails details;
    return verify(identity, report, dependency, &details);
}

int32_t metalcity_verify_title_dependency_v2(const char *identity, MetalCityTitleInspection *report,
                                            MetalCityTitleInspection *dependency, MetalCityTitlePairDetails *details) {
    return verify(identity, report, dependency, details);
}
#endif
