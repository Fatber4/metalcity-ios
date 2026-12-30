/* Adapted from BareMetalVI-iOS host_posix/system.rs. Slot allocation is
 * shared. Values belong to the registered guest TEB in this non-fiber runtime. */
enum { TITLE_FLS_SLOTS = 128, TITLE_FLS_CONTEXTS = 16 };
static struct { int used; u64 callback; } title_fls_slots[TITLE_FLS_SLOTS];
static struct { u8 *teb; u64 values[TITLE_FLS_SLOTS]; } title_fls_contexts[TITLE_FLS_CONTEXTS];
static u8 title_fls_lock;
static void title_call_fls_callback(u64 target, u64 value);

static void title_fls_acquire(void) {
    while (__atomic_test_and_set(&title_fls_lock, __ATOMIC_ACQUIRE)) {}
}

static void title_fls_release(void) {
    __atomic_clear(&title_fls_lock, __ATOMIC_RELEASE);
}

static void title_fls_reset(void) {
    title_fls_acquire();
    memset(title_fls_slots, 0, sizeof title_fls_slots);
    memset(title_fls_contexts, 0, sizeof title_fls_contexts);
    title_fls_release();
}

static unsigned title_fls_context(const u8 *teb) {
    for (unsigned i = 0; i < TITLE_FLS_CONTEXTS; ++i)
        if (title_fls_contexts[i].teb == teb) return i;
    return TITLE_FLS_CONTEXTS;
}

/* Match the pinned FLS exit order: take one value under the registry lock,
 * then let the owner call its destructor on the exiting guest thread. */
static u64 title_fls_take_exit(u8 *teb, unsigned index, u64 *value) {
    u64 callback = 0;
    title_fls_acquire();
    unsigned context = title_fls_context(teb);
    if (context < TITLE_FLS_CONTEXTS) {
        *value = title_fls_contexts[context].values[index];
        title_fls_contexts[context].values[index] = 0;
        if (*value && title_fls_slots[index].used) callback = title_fls_slots[index].callback;
    }
    title_fls_release();
    return callback;
}

static void title_fls_discard_thread(u8 *teb) {
    title_fls_acquire();
    unsigned context = title_fls_context(teb);
    if (context < TITLE_FLS_CONTEXTS)
        memset(&title_fls_contexts[context], 0, sizeof title_fls_contexts[context]);
    title_fls_release();
}

static u32 title_fls_reserve(u64 callback) {
    u32 index = UINT32_MAX;
    title_fls_acquire();
    for (unsigned i = 0; i < TITLE_FLS_SLOTS; ++i) {
        if (title_fls_slots[i].used) continue;
        title_fls_slots[i].used = 1;
        title_fls_slots[i].callback = callback;
        index = i;
        break;
    }
    title_fls_release();
    return index;
}

static void title_fls_alloc_import(Cpu *cpu) {
    u64 callback = cpu->r[1];
    cpu->r[0] = UINT32_MAX;
    if (!title_active_teb(cpu) || (callback && !title_callback_available(cpu, callback))) {
        title_error(cpu, 87);
        return;
    }
    cpu->r[0] = title_fls_reserve(callback);
    if (cpu->r[0] == UINT32_MAX) title_error(cpu, 8);
}

static void title_fls_free_import(Cpu *cpu) {
    u32 index = (u32)cpu->r[1];
    cpu->r[0] = 0;
    if (!title_active_teb(cpu) || index >= TITLE_FLS_SLOTS) {
        title_error(cpu, 87);
        return;
    }
    u64 pending[TITLE_FLS_CONTEXTS];
    unsigned count = 0;
    title_fls_acquire();
    u64 callback = title_fls_slots[index].callback;
    if (!title_fls_slots[index].used || (callback && !title_callback_available(cpu, callback))) {
        title_fls_release();
        title_error(cpu, 87);
        return;
    }
    title_fls_slots[index].used = 0;
    title_fls_slots[index].callback = 0;
    for (unsigned i = 0; i < TITLE_FLS_CONTEXTS; ++i) {
        u64 value = title_fls_contexts[i].values[index];
        title_fls_contexts[i].values[index] = 0;
        if (callback && value) pending[count++] = value;
    }
    title_fls_release();
    for (unsigned i = 0; i < count; ++i) title_call_fls_callback(callback, pending[i]);
    cpu->r[0] = 1;
}

static void title_fls_get_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    u32 index = (u32)cpu->r[1];
    cpu->r[0] = 0;
    if (!teb || index >= TITLE_FLS_SLOTS) {
        title_error(cpu, 87);
        return;
    }
    title_fls_acquire();
    int valid = title_fls_slots[index].used;
    if (valid) for (unsigned i = 0; i < TITLE_FLS_CONTEXTS; ++i) {
        if (title_fls_contexts[i].teb != teb) continue;
        cpu->r[0] = title_fls_contexts[i].values[index];
        break;
    }
    title_fls_release();
    title_error(cpu, valid ? 0 : 87);
}

static void title_fls_set_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    u32 index = (u32)cpu->r[1];
    cpu->r[0] = 0;
    if (!teb || index >= TITLE_FLS_SLOTS) {
        title_error(cpu, 87);
        return;
    }
    title_fls_acquire();
    if (!title_fls_slots[index].used) {
        title_fls_release();
        title_error(cpu, 87);
        return;
    }
    unsigned slot = TITLE_FLS_CONTEXTS;
    for (unsigned i = 0; i < TITLE_FLS_CONTEXTS; ++i) {
        if (title_fls_contexts[i].teb == teb) {
            slot = i;
            break;
        }
        if (!title_fls_contexts[i].teb && slot == TITLE_FLS_CONTEXTS) slot = i;
    }
    if (slot < TITLE_FLS_CONTEXTS) {
        title_fls_contexts[slot].teb = teb;
        title_fls_contexts[slot].values[index] = cpu->r[2];
        cpu->r[0] = 1;
    }
    title_fls_release();
    if (!cpu->r[0]) title_error(cpu, 8);
}
