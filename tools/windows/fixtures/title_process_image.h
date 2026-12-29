/* Map the validated PE byte ranges supplied by the local caller. The
 * guest's executable bytes are data. Only compiled dispatch entries run. */
static _Thread_local const u8 *title_process_input;
static _Thread_local size_t title_process_input_size;

static int title_process_map(const TitleImage *image, u8 *backing) {
    if (image != &groupmain_image || !title_process_input ||
        title_process_input_size != TITLE_MAIN_FILE_BYTES) return 0;
    for (unsigned i = 0; i < sizeof startup_main_ranges / sizeof *startup_main_ranges; ++i) {
        const TitleRawRange *range = &startup_main_ranges[i];
        if (range->rva > image->size || range->width > image->size - range->rva ||
            range->offset > title_process_input_size || range->width > title_process_input_size - range->offset)
            return 0;
        memcpy(backing + range->rva, title_process_input + range->offset, range->width);
    }
    return 1;
}

static int title_process_xmem_table(const TitleImage *image, const RtImg *mapped) {
#ifdef TITLE_MAIN_XMEM_TABLE_RVA
    u32 table = TITLE_MAIN_XMEM_TABLE_RVA;
    if (image != &groupmain_image || !in_section(image, table, 16, 0x40000000u, 0x20000000u)) return -1;
    for (unsigned i = 0; i < 2; ++i) {
        u32 target = startup_main_xmem_targets[i];
        u64 expected = 0;
        if (target) {
            if (!in_section(image, target, 1, 0x20000000u, 0x80000000u)) return -1;
            const RtEntry *entry = lookup(mapped, target);
            if (!entry || entry->pad) return -1;
            expected = (u64)mapped->base + target;
        }
        if (ld64(mapped->base + table + 8 * i) != expected) return -1;
    }
    return 1;
#else
    (void)image;
    (void)mapped;
    return 0;
#endif
}

static int title_process_relocate(const TitleImage *image, u8 *backing, u32 *applied) {
    u32 start = TITLE_MAIN_RELOC_RVA, size = TITLE_MAIN_RELOC_BYTES;
    if (!start || size < 8 || !in_section(image, start, size, 0x40000000u, 0x20000000u)) return 0;
    u64 end = (u64)start + size, previous = 0;
    for (u64 cursor = start; cursor < end;) {
        if (end - cursor < 8) return 0;
        u32 page = ld32(backing + cursor), bytes = ld32(backing + cursor + 4);
        if (page % 4096 || bytes < 8 || bytes % 4 || bytes > end - cursor) return 0;
        for (u32 offset = 8; offset < bytes; offset += 2) {
            u16 record = ld16(backing + cursor + offset);
            unsigned kind = record >> 12;
            if (!kind) continue;
            u64 slot = (u64)page + (record & 4095);
            if (kind != 10 || slot < previous ||
                !in_section(image, slot, 8, 0, 0) || (slot < end && slot + 8 > start)) return 0;
            u64 target = ld64(backing + slot) - image->preferred;
            if (!in_section(image, target, 1, 0, 0)) return 0;
            st64(backing + slot, (u64)backing + target);
            previous = slot + 8;
            ++*applied;
        }
        cursor += bytes;
    }
    return *applied == TITLE_MAIN_RELOC_COUNT;
}
