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

int32_t metalcity_inspect_title(const char *identity, MetalCityTitleInspection *report) {
    if (!identity || !report || __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    int32_t status = 2;
    u8 *backing = NULL;
    if (memcmp(identity, title_identity, sizeof title_identity) || images_n() || *rt_unit.img ||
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
        if (!in_section(slot, 8, 0, 0x20000000) || ld64(backing + slot) != ld64(title_image + slot)) goto done;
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
    status = 0;
done:
    if (report->registered == 1) {
        free(images[0].hash);
        memset(&images[0], 0, sizeof images[0]);
        *rt_unit.img = NULL;
        __atomic_store_n(&n_images, 0, __ATOMIC_RELEASE);
    }
    free(backing);
    report->liveAllocations = images_n();
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
