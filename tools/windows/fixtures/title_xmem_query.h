/* XMem memory information layout adapted from the pinned GPL-3.0-or-later
 * BareMetalVI-iOS modules/xmem_posix.rs::BasicInformation. Expose the guest
 * registry's logical regions without querying the host address space. */
typedef struct {
    u64 base, allocationBase;
    u32 allocationProtection, partition;
    u64 bytes;
    u32 state, protection, kind, padding;
    u64 flags;
    u32 tagCode;
    u8 tag[4];
} TitleXMemInformation;
_Static_assert(sizeof(TitleXMemInformation) == 64, "XMem query ABI size");

static void title_xmem_region(TitleXMemInformation *info, u64 base, u64 allocationBase,
                              u64 bytes, u32 protection) {
    *info = (TitleXMemInformation){
        .base = base, .allocationBase = allocationBase, .allocationProtection = protection,
        .bytes = bytes, .state = 0x1000, .protection = protection, .kind = 0x20000,
    };
}

static int title_xmem_heap_region(u64 address, TitleXMemInformation *info) {
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        u64 base = (u64)title_heap[i].pointer;
        if (base && address >= base && address - base < title_heap[i].bytes) {
            title_xmem_region(info, base, base, title_heap[i].bytes, 4);
            return 1;
        }
    }
    return 0;
}

static int title_xmem_image_region(u64, TitleXMemInformation *);

static void title_xmem_virtual_query_import(Cpu *cpu) {
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    u8 *out = title_guest_output(cpu->r[8], sizeof(TitleXMemInformation), 8);
    if (!out || (cpu->r[1] && cpu->r[1] != UINT64_MAX)) {
        title_error(cpu, 87);
        return;
    }
    TitleXMemInformation info;
    if (!title_xmem_heap_region(cpu->r[2], &info) && !title_xmem_image_region(cpu->r[2], &info)) {
        title_error(cpu, 487);
        return;
    }
    memcpy(out, &info, sizeof info);
    cpu->r[0] = 1;
}
