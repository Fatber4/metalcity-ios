/* Compiled inside the private RT_MULTI host to reuse its registry and lookup. */
#include "TitleInspectionABI.h"
#include "title_image.h"

extern const RtUnit rt_unit;
static u8 busy;

static int in_section(u64 rva, u32 width, u32 required, u32 forbidden) {
    for (unsigned i = 0; i < title_section_count; ++i) {
        const TitleSection *section = &title_sections[i];
        if ((section->flags & required) != required || (section->flags & forbidden)) continue;
        if (rva >= section->rva && width <= section->size && rva - section->rva <= section->size - width)
            return 1;
    }
    return 0;
}

static const char copy_import_name[] = "vcruntime140.dll!memcpy";

/* Win64 RCX, RDX, R8 and RAX. The diagnostic only grants access to
 * the registered PE image. Future execution needs stack and heap validation. */
static void title_copy_import(Cpu *cpu) {
    u64 base = (u64)*rt_unit.img;
    u64 dest = cpu->r[1], source = cpu->r[2], size = cpu->r[8];
    cpu->r[0] = 0;
    if (!base || size > sizeof title_image || dest < base || source < base ||
        !in_section(dest - base, (u32)size, 0x80000000, 0x20000000) ||
        !in_section(source - base, (u32)size, 0x40000000, 0) ||
        (size && (dest >= source ? dest - source : source - dest) < size)) return;
    if (size) memcpy((void *)dest, (const void *)source, (size_t)size);
    cpu->r[0] = dest;
}

int32_t metalcity_verify_title_imports_v2(const char *identity, MetalCityTitleInspection *report) {
    if (!identity || !report || __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    int32_t status = 2;
    u8 *backing = NULL;
    report->unresolved = title_import_count;
    if (memcmp(identity, title_identity, sizeof title_identity) || images_n() || n_imps || *rt_unit.img ||
        !*rt_unit.n || *rt_unit.n > 4096) goto done;
    for (unsigned i = 0; i < *rt_unit.n; ++i) {
        const RtEntry *item = &rt_unit.tab[i];
        if (!item->fn || !in_section(item->rva, 1, 0x20000000, 0x80000000) ||
            (i && item->rva < rt_unit.tab[i - 1].rva)) goto done;
    }
    u64 start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    backing = malloc(sizeof title_image);
    if (!backing || (u64)backing > UINT64_MAX - sizeof title_image || (u64)backing == title_preferred) goto done;
    memcpy(backing, title_image, sizeof title_image);
    report->imageBytes = sizeof title_image;
    rt_image_add(backing, sizeof title_image, &rt_unit);
    report->registered = images_n();
    report->registrationNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;
    if (report->registered != 1 || *rt_unit.img != backing) goto done;

    start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (unsigned i = 0; i < title_fixup_count; ++i) {
        const TitleFixup *fixup = &title_fixups[i];
        if (!in_section(fixup->slot, 8, 0, 0) || !in_section(fixup->target, 1, 0, 0)) goto done;
        u64 original = ld64(backing + fixup->slot);
        if (original != title_preferred + fixup->target) goto done;
        st64(backing + fixup->slot, original - title_preferred + (u64)backing);
        if (ld64(backing + fixup->slot) != (u64)(backing + fixup->target)) goto done;
        ++report->relocations;
    }
    report->relocationNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;

    start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (unsigned i = 0; i < title_import_count; ++i) {
        u32 slot = title_import_slots[i];
        if (slot % 8 || !in_section(slot, 8, 0, 0x20000000) ||
            ld64(backing + slot) != ld64(title_image + slot) || title_import_kinds[i] > 1) {
            ++report->invalidBindings;
            goto done;
        }
        for (unsigned j = 0; j < i; ++j) {
            if (slot == title_import_slots[j]) {
                ++report->invalidBindings;
                goto done;
            }
        }
        report->supported += title_import_kinds[i];
        ++report->imports;
    }
    report->importNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;

    start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (unsigned i = 0; i < title_function_count; ++i) {
        const RtEntry *entry = lookup(&images[0], title_functions[i]);
        if (!entry || entry->pad) goto done;
        ++report->functions;
    }
    for (unsigned i = 0; i < title_export_count; ++i)
        if (lookup(&images[0], title_exports[i])) ++report->exportsMapped;
    report->mappingNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;
    start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (unsigned i = 0; i < title_import_count; ++i) {
        if (!title_import_kinds[i]) continue;
        RtImport entry = {.name = copy_import_name, .raw = title_copy_import};
        unsigned index = n_imps;
        if (index >= MAX_IMPORTS) {
            ++report->invalidBindings;
            goto done;
        }
        u64 token = rt_import_bind(&entry);
        u8 *slot = backing + title_import_slots[i];
        st64(slot, token);
        const char *name = rt_import_name(token);
        if (ld64(slot) != (u64)(imp_area + (size_t)index * 16) ||
            n_imps != index + 1 || !name || memcmp(name, copy_import_name, sizeof copy_import_name) ||
            imps[index].raw != title_copy_import) {
            ++report->invalidBindings;
            goto done;
        }
        ++report->bound;
    }
    report->bindingNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;
    report->unresolved -= report->bound;
    status = 0;
done:
    if (report->registered == 1) {
        for (unsigned i = 0; i < n_imps; ++i) {
            free((void *)imps[i].name);
            memset(&imps[i], 0, sizeof imps[i]);
        }
        __atomic_store_n(&n_imps, 0, __ATOMIC_RELEASE);
        free(images[0].hash);
        memset(&images[0], 0, sizeof images[0]);
        *rt_unit.img = NULL;
        __atomic_store_n(&n_images, 0, __ATOMIC_RELEASE);
    }
    free(backing);
    if (status) report->bound = 0;
    report->liveAllocations = images_n() + n_imps;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
