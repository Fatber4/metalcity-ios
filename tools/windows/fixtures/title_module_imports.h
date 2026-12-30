/* Guest-only subset of the pinned BareMetalVI-iOS modules/kernel.rs.
 * The host supplies live RT_MULTI images and validated export addresses. */
enum { TITLE_NAME_CAP = 260, TITLE_MODULE_LIMIT = 32 };

typedef struct {
    const char *name;
    u32 ordinal, rva;
} TitleNamedExport;

typedef struct {
    const char *name;
    const TitleNamedExport *exports;
    unsigned exportCount;
    u64 base;
    u32 runtimeTableRVA, runtimeTableCount;
    u32 entryRVA;
    int hasTLS;
} TitleModule;

static int title_module_at(unsigned index, TitleModule *module);
static u64 title_export_address(const TitleModule *module, u32 rva);
static int title_module_retain(unsigned index, u64 base);
static int title_module_release(unsigned index, u64 base);
static u8 title_thread_calls_disabled[TITLE_MODULE_LIMIT];

static void title_thread_notices_reset(void) {
    memset(title_thread_calls_disabled, 0, sizeof title_thread_calls_disabled);
}

static void title_error(Cpu *cpu, u32 error) {
    u8 *teb = title_active_teb(cpu);
    if (teb) st32(teb + TITLE_TEB_ERROR, error);
}

/* Adapted from BareMetalVI-iOS native/run.rs::disable_thread_calls and
 * notify_threads. The registry remains stable until session teardown.
 * The scheduler passes module indices in load order. */
static void title_disable_thread_calls_import(Cpu *cpu) {
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    TitleModule module;
    for (unsigned i = 0; i < TITLE_MODULE_LIMIT && title_module_at(i, &module); ++i) {
        if (cpu->r[1] != module.base) continue;
        if (module.hasTLS) {
            title_error(cpu, 207); /* ERROR_RING2_STACK_IN_USE */
            return;
        }
        __atomic_store_n(&title_thread_calls_disabled[i], 1, __ATOMIC_RELEASE);
        cpu->r[0] = 1;
        return;
    }
    title_error(cpu, 6);
}

static u64 title_thread_notice_target(unsigned index) {
    TitleModule module;
    if (index >= TITLE_MODULE_LIMIT || !title_module_at(index, &module) ||
        module.hasTLS || !module.entryRVA ||
        __atomic_load_n(&title_thread_calls_disabled[index], __ATOMIC_ACQUIRE)) return 0;
    return module.base + module.entryRVA;
}

static int title_read_name(u64 source, unsigned width, char name[TITLE_NAME_CAP]) {
    if (!source || source % width) return 0;
    for (unsigned i = 0; i < TITLE_NAME_CAP; ++i) {
        unsigned offset = i * width;
        if (offset > UINT64_MAX - source || !title_access(source + offset, width, 0x40000000, 0))
            return 0;
        const u8 *character = (const u8 *)(source + offset);
        if ((width == 2 && character[1]) || character[0] > 127) return 0;
        name[i] = (char)character[0];
        if (!name[i]) return i != 0;
    }
    return 0;
}

static int title_module_name_equal(const char *requested, const char *mapped) {
    for (; *requested && *mapped; ++requested, ++mapped) {
        char a = *requested, b = *mapped;
        if (a >= 'A' && a <= 'Z') a += 'a' - 'A';
        if (b >= 'A' && b <= 'Z') b += 'a' - 'A';
        if (a != b) return 0;
    }
    return !*requested && !*mapped;
}

static int title_export_name_equal(const char *requested, const char *mapped) {
    if (!mapped) return 0;
    while (*requested && *requested == *mapped) {
        ++requested;
        ++mapped;
    }
    return *requested == *mapped;
}

static int title_module_by_handle(u64 handle, TitleModule *module) {
    if (!handle) return 0; /* The inspection session has no guest EXE. */
    for (unsigned i = 0; title_module_at(i, module); ++i)
        if (module->base == handle) return 1;
    return 0;
}

static unsigned title_module_find_name(u64 source, unsigned width, TitleModule *module) {
    char name[TITLE_NAME_CAP];
    if (!title_read_name(source, width, name)) return TITLE_MODULE_LIMIT;
    unsigned len = 0;
    int hasExtension = 0;
    for (; name[len]; ++len) if (name[len] == '.') hasExtension = 1;
    if (!hasExtension && len <= sizeof name - sizeof ".dll")
        memcpy(name + len, ".dll", sizeof ".dll");
    for (unsigned i = 0; i < TITLE_MODULE_LIMIT && title_module_at(i, module); ++i) {
        if (!title_module_name_equal(name, module->name)) continue;
#ifdef TITLE_CHECKED_RUNTIME
        if (!title_module_dynamic_available(module->base)) break;
#endif
        return i;
    }
    return TITLE_MODULE_LIMIT;
}

static void title_module_handle(Cpu *cpu, unsigned width, int retain) {
    cpu->r[0] = 0;
    if (!retain && !cpu->r[1] && title_active_teb(cpu) && title_main_base()) {
        cpu->r[0] = title_main_base();
        return;
    }
    TitleModule module;
    unsigned index = title_module_find_name(cpu->r[1], width, &module);
    if (index == TITLE_MODULE_LIMIT) {
        title_error(cpu, 126); /* ERROR_MOD_NOT_FOUND */
        return;
    }
    if (retain && !title_module_retain(index, module.base)) {
        title_error(cpu, 8); /* ERROR_NOT_ENOUGH_MEMORY */
        return;
    }
    cpu->r[0] = module.base;
}

static void title_module_handle_a_import(Cpu *cpu) { title_module_handle(cpu, 1, 0); }
static void title_module_handle_w_import(Cpu *cpu) { title_module_handle(cpu, 2, 0); }

/* Adapt the pinned modules/kernel.rs lookup-first loader branch.
 * The diagnostic can retain a prepared image but has no load or attach phase. */
static void title_load_library_a_import(Cpu *cpu) { title_module_handle(cpu, 1, 1); }
static void title_load_library_w_import(Cpu *cpu) { title_module_handle(cpu, 2, 1); }

static void title_load_library_ex(Cpu *cpu, unsigned width) {
    if (cpu->r[2] || (u32)cpu->r[8]) {
        cpu->r[0] = 0;
        title_error(cpu, cpu->r[2] ? 87 : 50); /* INVALID_PARAMETER or NOT_SUPPORTED */
        return;
    }
    title_module_handle(cpu, width, 1);
}

static void title_load_library_ex_a_import(Cpu *cpu) { title_load_library_ex(cpu, 1); }
static void title_load_library_ex_w_import(Cpu *cpu) { title_load_library_ex(cpu, 2); }

/* Prepared images carry a process reference until supervised teardown.
 * FreeLibrary releases only an explicit reference acquired by this bridge. */
static void title_free_library_import(Cpu *cpu) {
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    TitleModule module;
    for (unsigned i = 0; title_module_at(i, &module); ++i) {
        if (cpu->r[1] != module.base) continue;
        if (title_module_release(i, module.base)) {
            cpu->r[0] = 1;
            return;
        }
        break;
    }
    title_error(cpu, 6);
}

static void title_module_handle_ex_w_import(Cpu *cpu) {
    const u32 flags = (u32)cpu->r[1];
    enum { PIN = 1, UNCHANGED_REFCOUNT = 2, FROM_ADDRESS = 4 };
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    u8 *out = title_guest_output(cpu->r[8], 8, 8);
    if (!out || (flags & ~(PIN | UNCHANGED_REFCOUNT | FROM_ADDRESS)) ||
        (flags & (PIN | UNCHANGED_REFCOUNT)) == (PIN | UNCHANGED_REFCOUNT)) {
        title_error(cpu, 87);
        return;
    }
    TitleModule module;
    unsigned index = TITLE_MODULE_LIMIT;
    if ((flags & FROM_ADDRESS) || !cpu->r[2]) {
        u64 base = flags & FROM_ADDRESS ? title_registered_pc_base(cpu->r[2]) : title_main_base();
        for (unsigned i = 0; base && i < TITLE_MODULE_LIMIT && title_module_at(i, &module); ++i)
            if (module.base == base) { index = i; break; }
#ifdef TITLE_CHECKED_RUNTIME
        if (index < TITLE_MODULE_LIMIT && !title_module_dynamic_available(module.base))
            index = TITLE_MODULE_LIMIT;
#endif
    } else {
        index = title_module_find_name(cpu->r[2], 2, &module);
    }
    if (index == TITLE_MODULE_LIMIT) {
        st64(out, 0);
        title_error(cpu, 126);
        return;
    }
    /* A prepared mapping already stays pinned until process teardown. */
    if (!(flags & UNCHANGED_REFCOUNT) && !title_module_retain(index, module.base)) {
        st64(out, 0);
        title_error(cpu, 8);
        return;
    }
    st64(out, module.base);
    cpu->r[0] = 1;
}

static void title_proc_address_import(Cpu *cpu) {
    cpu->r[0] = 0;
    TitleModule module;
    if (!title_module_by_handle(cpu->r[1], &module)
#ifdef TITLE_CHECKED_RUNTIME
        || !title_module_dynamic_available(module.base)
#endif
    ) {
        title_error(cpu, 6); /* ERROR_INVALID_HANDLE */
        return;
    }
    u64 symbol = cpu->r[2];
    char name[TITLE_NAME_CAP];
    if (symbol && (symbol <= UINT16_MAX || title_read_name(symbol, 1, name))) {
        for (unsigned i = 0; i < module.exportCount; ++i) {
            const TitleNamedExport *entry = &module.exports[i];
            if (symbol <= UINT16_MAX ? entry->ordinal != symbol :
                    !title_export_name_equal(name, entry->name)) continue;
            cpu->r[0] = title_export_address(&module, entry->rva);
            if (cpu->r[0]) return;
        }
    }
    title_error(cpu, 127); /* ERROR_PROC_NOT_FOUND */
}

static void title_module_filename(Cpu *cpu, unsigned width) {
    TitleModule module;
    cpu->r[0] = 0;
    if (!title_module_by_handle(cpu->r[1] ? cpu->r[1] : title_main_base(), &module)) {
        title_error(cpu, 6);
        return;
    }
    u32 capacity = (u32)cpu->r[8];
    if (!capacity || capacity > UINT32_MAX / width) {
        title_error(cpu, 122);
        return;
    }
    char path[TITLE_NAME_CAP];
    const char root[] = "G:\\";
    unsigned len = sizeof root - 1;
    memcpy(path, root, len);
    for (unsigned i = 0; module.name[i]; ++i) {
        if (len >= sizeof path - 1) {
            title_error(cpu, 122);
            return;
        }
        path[len++] = module.name[i];
    }
    unsigned count = capacity <= len ? capacity - 1 : len;
    u8 *output = title_guest_output(cpu->r[2], (count + 1) * width, width);
    if (!output) {
        title_error(cpu, 87); /* ERROR_INVALID_PARAMETER */
        return;
    }
    for (unsigned i = 0; i < count; ++i) {
        if (width == 2) st16(output + 2 * i, (u8)path[i]);
        else output[i] = (u8)path[i];
    }
    if (width == 2) st16(output + 2 * count, 0);
    else output[count] = 0;
    cpu->r[0] = count < len ? capacity : count;
    title_error(cpu, count < len ? 122 : 0);
}
static void title_module_filename_import(Cpu *cpu) { title_module_filename(cpu, 2); }
static void title_module_filename_a_import(Cpu *cpu) { title_module_filename(cpu, 1); }

/* RtlLookupFunctionEntry from native/seh/dispatch.rs. Like the upstream
 * implementation, this can look up an entry without using the history cache.
 * It reads only the validated, immutable AMD64 exception table. */
static void title_lookup_function_import(Cpu *cpu) {
    u64 pc = cpu->r[1], output = cpu->r[2], base = title_registered_pc_base(pc);
    u8 *imageBase = output ? title_guest_output(output, 8, 8) : NULL;
    cpu->r[0] = 0;
    if (output && !imageBase) return;
    if (imageBase) st64(imageBase, 0);
    TitleModule module;
    if (!title_module_by_handle(base, &module)) return;
    u64 rva = pc - base;
    u32 low = 0, high = module.runtimeTableCount;
    while (low < high) {
        u32 index = low + (high - low) / 2;
        u64 address = base + module.runtimeTableRVA + (u64)index * 12;
        if (!title_access(address, 12, 0x40000000, 0xa0000000)) return;
        const u8 *entry = (const u8 *)address;
        if (rva < ld32(entry)) high = index;
        else if (rva >= ld32(entry + 4)) low = index + 1;
        else {
            if (imageBase) st64(imageBase, base);
            cpu->r[0] = address;
            return;
        }
    }
}
