/* Included by the diagnostic and the synthetic handler test.
 * The host supplies the registered image checks and clock/process values. */
enum TitleImportKind {
    TITLE_IMPORT_UNSUPPORTED,
    TITLE_IMPORT_COPY,
    TITLE_IMPORT_COUNTER,
    TITLE_IMPORT_FILETIME,
    TITLE_IMPORT_PROCESS_ID,
    TITLE_IMPORT_MALLOC,
    TITLE_IMPORT_CALLOC,
    TITLE_IMPORT_FREE,
    TITLE_IMPORT_STRNCMP,
    TITLE_IMPORT_THREAD_ID,
    TITLE_IMPORT_GET_LAST_ERROR,
    TITLE_IMPORT_SET_LAST_ERROR,
    TITLE_IMPORT_CURRENT_PROCESS,
    TITLE_IMPORT_PC_TO_FILE_HEADER,
    TITLE_IMPORT_LIMIT
};

/* Offsets from pinned native/teb.rs. This prefix carries identity and
 * last-error state only. It does not expose PE TLS, the PEB or a guest stack. */
enum { TITLE_TEB_ID = 0x48, TITLE_TEB_ERROR = 0x68, TITLE_TEB_BYTES = 0x70 };

static void title_teb_initialize(u8 *teb, u32 processID, u32 threadID) {
    memset(teb, 0, TITLE_TEB_BYTES);
    st64(teb + 0x30, (u64)teb);
    st64(teb + 0x40, processID);
    st64(teb + TITLE_TEB_ID, threadID);
}

static void title_thread_id_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    cpu->r[0] = teb ? ld32(teb + TITLE_TEB_ID) : 0;
}

static void title_get_last_error_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    cpu->r[0] = teb ? ld32(teb + TITLE_TEB_ERROR) : 0;
}

static void title_set_last_error_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    if (teb) st32(teb + TITLE_TEB_ERROR, (u32)cpu->r[1]);
}

/* Pinned host_posix/system.rs uses the Win64 current-process pseudo handle.
 * The value never enters the owned handle table. */
static void title_current_process_import(Cpu *cpu) {
    cpu->r[0] = UINT64_MAX;
}

enum { TITLE_HEAP_SLOTS = 64, TITLE_HEAP_BUDGET = 1024 * 1024, TITLE_STRING_LIMIT = 65536 };
static struct { u8 *pointer; u32 bytes; } title_heap[TITLE_HEAP_SLOTS];
static u32 title_heap_bytes;

static void title_heap_clear(void) {
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        if (title_heap[i].pointer) title_host_release(title_heap[i].pointer);
    }
    memset(title_heap, 0, sizeof title_heap);
    title_heap_bytes = 0;
}

static int title_access(u64 ptr, u32 width, u32 required, u32 forbidden) {
    if (title_guest_range(ptr, width, required, forbidden)) return 1;
    if (required & ~0xc0000000u || forbidden & 0xc0000000u) return 0;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        u64 base = (u64)title_heap[i].pointer;
        if (base && ptr >= base && ptr - base < title_heap[i].bytes &&
            width <= title_heap[i].bytes - (ptr - base)) return 1;
    }
    return 0;
}

/* The pinned UCRT uses Win64 size_t and turns zero-sized requests into
 * one-byte host allocations. This diagnostic bounds ownership and capacity. */
static u64 title_heap_allocate(u64 bytes, int zero) {
    if (!bytes) bytes = 1;
    if (bytes <= TITLE_HEAP_BUDGET - title_heap_bytes) {
        for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
            if (title_heap[i].pointer) continue;
            u8 *pointer = title_host_allocate((u32)bytes);
            if (!pointer) break;
            if ((u64)pointer % 16) {
                title_host_release(pointer);
                break;
            }
            if (zero) memset(pointer, 0, (size_t)bytes);
            title_heap[i].pointer = pointer;
            title_heap[i].bytes = (u32)bytes;
            title_heap_bytes += (u32)bytes;
            return (u64)pointer;
        }
    }
    return 0;
}

static void title_malloc_import(Cpu *cpu) {
    cpu->r[0] = title_heap_allocate(cpu->r[1], 0);
}

static void title_calloc_import(Cpu *cpu) {
    u64 count = cpu->r[1], width = cpu->r[2];
    if (width && count > UINT64_MAX / width) {
        cpu->r[0] = 0;
        return;
    }
    cpu->r[0] = title_heap_allocate(count * width, 1);
}

static void title_free_import(Cpu *cpu) {
    u64 address = cpu->r[1];
    if (!address) return;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        if ((u64)title_heap[i].pointer != address) continue;
        title_host_release(title_heap[i].pointer);
        title_heap_bytes -= title_heap[i].bytes;
        title_heap[i].pointer = NULL;
        title_heap[i].bytes = 0;
        return;
    }
    /* Reject foreign, interior and already-freed pointers. */
}

static void title_strncmp_import(Cpu *cpu) {
    u64 a = cpu->r[1], b = cpu->r[2], n = cpu->r[8];
    for (u64 i = 0; i < n; ++i) {
        if (i == TITLE_STRING_LIMIT || i > UINT64_MAX - a || i > UINT64_MAX - b ||
            !title_access(a + i, 1, 0x40000000, 0) || !title_access(b + i, 1, 0x40000000, 0)) {
            rt_trap("title strncmp: invalid guest read or diagnostic limit");
            return;
        }
        u8 left = *(const u8 *)(a + i), right = *(const u8 *)(b + i);
        if (left != right || !left) {
            cpu->r[0] = (u32)(left == right ? 0 : left < right ? -1 : 1);
            return;
        }
    }
    cpu->r[0] = 0;
}

static u8 *title_guest_output(u64 ptr, u32 width, u32 alignment) {
    if (ptr % alignment || !title_access(ptr, width, 0x80000000, 0x20000000)) return NULL;
    return (u8 *)ptr;
}

/* Same lookup and output contract as native/seh/dispatch.rs, limited to
 * registered PE mappings and an owned writable guest output. */
static void title_pc_to_file_header_import(Cpu *cpu) {
    u64 address = cpu->r[2];
    u8 *output = address ? title_guest_output(address, 8, 8) : NULL;
    cpu->r[0] = 0;
    if (address && !output) return;
    u64 base = title_registered_pc_base(cpu->r[1]);
    if (output) st64(output, base);
    cpu->r[0] = base;
}

/* Win64 RCX, RDX, R8 and RAX. Only the registered image is available. */
static void title_copy_import(Cpu *cpu) {
    u64 dest = cpu->r[1], source = cpu->r[2], size = cpu->r[8];
    cpu->r[0] = 0;
    if (size > UINT32_MAX || !title_access(source, (u32)size, 0x40000000, 0) ||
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
    [TITLE_IMPORT_MALLOC] = {"api-ms-win-crt-heap-l1-1-0.dll!malloc", title_malloc_import},
    [TITLE_IMPORT_CALLOC] = {"api-ms-win-crt-heap-l1-1-0.dll!calloc", title_calloc_import},
    [TITLE_IMPORT_FREE] = {"api-ms-win-crt-heap-l1-1-0.dll!free", title_free_import},
    [TITLE_IMPORT_STRNCMP] = {"api-ms-win-crt-string-l1-1-0.dll!strncmp", title_strncmp_import},
    [TITLE_IMPORT_THREAD_ID] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentThreadId", title_thread_id_import},
    [TITLE_IMPORT_GET_LAST_ERROR] = {"api-ms-win-core-errorhandling-l1-1-0.dll!GetLastError", title_get_last_error_import},
    [TITLE_IMPORT_SET_LAST_ERROR] = {"api-ms-win-core-errorhandling-l1-1-0.dll!SetLastError", title_set_last_error_import},
    [TITLE_IMPORT_CURRENT_PROCESS] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentProcess", title_current_process_import},
    [TITLE_IMPORT_PC_TO_FILE_HEADER] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlPcToFileHeader", title_pc_to_file_header_import},
};
