/* Included by the diagnostic and the synthetic handler test.
 * The host supplies the registered image checks and clock/process values. */
enum TitleImportKind {
    TITLE_IMPORT_UNSUPPORTED,
    TITLE_IMPORT_COPY,
    TITLE_IMPORT_COUNTER,
    TITLE_IMPORT_FILETIME,
    TITLE_IMPORT_PROCESS_ID,
    TITLE_IMPORT_LIMIT
};

static u8 *title_guest_output(u64 ptr, u32 width, u32 alignment) {
    u64 base = (u64)*rt_unit.img;
    if (!base || ptr < base || ptr % alignment ||
        !in_section(ptr - base, width, 0x80000000, 0x20000000)) return NULL;
    return (u8 *)ptr;
}

/* Win64 RCX, RDX, R8 and RAX. Only the registered image is available. */
static void title_copy_import(Cpu *cpu) {
    u64 base = (u64)*rt_unit.img;
    u64 dest = cpu->r[1], source = cpu->r[2], size = cpu->r[8];
    cpu->r[0] = 0;
    if (size > sizeof title_image || source < base ||
        !in_section(source - base, (u32)size, 0x40000000, 0) ||
        (size && (dest >= source ? dest - source : source - dest) < size)) return;
    u8 *output = title_guest_output(dest, (u32)size, 1);
    if (!output) return;
    if (size) memcpy(output, (const void *)source, (size_t)size);
    cpu->r[0] = dest;
}

static void title_counter_import(Cpu *cpu) {
    u8 *output = title_guest_output(cpu->r[1], 8, 8);
    cpu->r[0] = 0;
    if (!output) return;
    u64 ticks = title_monotonic_ns();
    if (ticks > INT64_MAX) return;
    st64(output, ticks);
    cpu->r[0] = 1;
}

/* FILETIME is two little-endian 32-bit words. Its Win64 alignment is four. */
static void title_filetime_import(Cpu *cpu) {
    u8 *output = title_guest_output(cpu->r[1], 8, 4);
    if (!output) return;
    u64 nanoseconds = title_realtime_ns();
    if (nanoseconds == UINT64_MAX) return;
    u64 ticks = 116444736000000000ull + nanoseconds / 100;
    st32(output, (u32)ticks);
    st32(output + 4, (u32)(ticks >> 32));
}

static void title_process_id_import(Cpu *cpu) {
    cpu->r[0] = title_process_id();
}

/* Win64 return values are written by the raw adapters. All IAT values remain
 * opaque dispatch tokens owned by the pinned runtime registry. */
static const struct {
    const char *name;
    void (*handler)(Cpu *);
} title_import_adapters[TITLE_IMPORT_LIMIT] = {
    [TITLE_IMPORT_COPY] = {"vcruntime140.dll!memcpy", title_copy_import},
    [TITLE_IMPORT_COUNTER] = {"api-ms-win-core-profile-l1-1-0.dll!QueryPerformanceCounter", title_counter_import},
    [TITLE_IMPORT_FILETIME] = {"api-ms-win-core-sysinfo-l1-1-0.dll!GetSystemTimeAsFileTime", title_filetime_import},
    [TITLE_IMPORT_PROCESS_ID] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentProcessId", title_process_id_import},
};
