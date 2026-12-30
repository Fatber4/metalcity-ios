/* Bounded adaptation of host_posix/ucrt/runtime.rs::run_table. */
static int title_callback_available(const Cpu *cpu, u64 address);
static u32 title_call_initializer(u64 address);
enum { TITLE_INITIALIZER_LIMIT = 128 };

/* Separate normal and quick exit lists, following the pinned UCRT. */
typedef struct {
    u64 callbacks[TITLE_INITIALIZER_LIMIT];
    unsigned count;
    int running;
} TitleCrtExitList;

static TitleCrtExitList title_crt_exit, title_crt_quick_exit;

static void title_crt_exit_reset(void) {
    memset(&title_crt_exit, 0, sizeof title_crt_exit);
    memset(&title_crt_quick_exit, 0, sizeof title_crt_quick_exit);
}

static void title_crt_register_exit(Cpu *cpu, TitleCrtExitList *list) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    u64 callback = cpu->r[1];
    cpu->r[0] = UINT32_MAX;
    if (!thread) return;
    if (!callback || !title_callback_available(cpu, callback)) {
        thread->crtErrno = 22;
        return;
    }
    if (list->count == TITLE_INITIALIZER_LIMIT) {
        thread->crtErrno = 12;
        return;
    }
    list->callbacks[list->count++] = callback;
    cpu->r[0] = 0;
}

static void title_crt_atexit_import(Cpu *cpu) { title_crt_register_exit(cpu, &title_crt_exit); }
static void title_crt_at_quick_exit_import(Cpu *cpu) { title_crt_register_exit(cpu, &title_crt_quick_exit); }

static void title_crt_drain_exit(Cpu *cpu, TitleCrtExitList *list) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (!thread || list->running) return;
    list->running = 1;
    unsigned executed = 0;
    while (list->count) {
        u64 callback = list->callbacks[list->count - 1];
        if (executed == TITLE_INITIALIZER_LIMIT || !title_callback_available(cpu, callback)) {
            thread->crtErrno = 22;
            break;
        }
        list->callbacks[--list->count] = 0;
        ++executed;
        (void)title_call_initializer(callback);
    }
    list->running = 0;
}

static void title_cexit_import(Cpu *cpu) { title_crt_drain_exit(cpu, &title_crt_exit); }

static u32 title_run_initializers(Cpu *cpu, int stopOnError) {
    u64 first = cpu->r[1], end = cpu->r[2];
    if (first == end) return 0;
    if (first % 8 || end % 8 || end < first || end - first > TITLE_INITIALIZER_LIMIT * 8 ||
        !title_access(first, (u32)(end - first), 0x40000000, 0x20000000))
        return UINT32_MAX;
    /* Check every target before the first callback and keep a snapshot so a
     * callback cannot rewrite an entry after validation. */
    u64 callbacks[TITLE_INITIALIZER_LIMIT];
    unsigned count = (unsigned)((end - first) / 8);
    for (unsigned i = 0; i < count; ++i) {
        callbacks[i] = ld64((const u8 *)(first + 8ull * i));
        if (callbacks[i] && !title_callback_available(cpu, callbacks[i])) return UINT32_MAX;
    }
    for (unsigned i = 0; i < count; ++i) {
        if (!callbacks[i]) continue;
        if (!title_callback_available(cpu, callbacks[i])) return UINT32_MAX;
        u32 value = title_call_initializer(callbacks[i]);
        if (stopOnError && value) return value;
    }
    return 0;
}

static void title_initterm_import(Cpu *cpu) {
    (void)title_run_initializers(cpu, 0);
}

static void title_initterm_e_import(Cpu *cpu) {
    cpu->r[0] = title_run_initializers(cpu, 1);
}

static void title_register_onexit_import(Cpu *cpu) {
    u64 address = cpu->r[1], callback = cpu->r[2];
    u8 *table = title_guest_output(address, 24, 8);
    cpu->r[0] = UINT32_MAX;
    if (!table || !callback || !title_callback_available(cpu, callback) ||
        !title_access(address, 24, 0x40000000u, 0)) return;
    u64 first = ld64(table), last = ld64(table + 8), end = ld64(table + 16);
    if (!first && !last && !end) {
        first = title_heap_allocate(TITLE_INITIALIZER_LIMIT * 8, 1);
        if (!first) return;
        last = first;
        end = first + TITLE_INITIALIZER_LIMIT * 8;
        st64(table, first);
        st64(table + 16, end);
    }
    if (!first || (first | last | end) % 8 || first > last || last >= end ||
        end - first > TITLE_INITIALIZER_LIMIT * 8 ||
        (address >= first ? address - first < end - first : first - address < 24)) return;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        if ((u64)title_heap[i].pointer != first || title_heap[i].attributes != UINT64_MAX ||
            end - first > title_heap[i].bytes) continue;
        st64((void *)last, callback);
        st64(table + 8, last + 8);
        cpu->r[0] = 0;
        return;
    }
}

/* Adapted from host_posix/ucrt/runtime.rs::_execute_onexit_table.
 * The callback storage must belong to this session's CRT heap. */
static void title_execute_onexit_import(Cpu *cpu) {
    u64 address = cpu->r[1];
    u8 *table = title_guest_output(address, 24, 8);
    cpu->r[0] = UINT32_MAX;
    if (!table || !title_access(address, 24, 0x40000000, 0)) return;
    u64 first = ld64(table), last = ld64(table + 8), end = ld64(table + 16);
    if (!first && !last && !end) {
        cpu->r[0] = 0;
        return;
    }
    if (!first || first % 8 || last % 8 || end % 8 || first > last || last > end ||
        end - first > TITLE_INITIALIZER_LIMIT * 8 ||
        (address >= first ? address - first < end - first : first - address < 24)) return;
    unsigned allocation = 0;
    while (allocation < TITLE_HEAP_SLOTS && (u64)title_heap[allocation].pointer != first)
        ++allocation;
    if (allocation == TITLE_HEAP_SLOTS || title_heap[allocation].attributes != UINT64_MAX ||
        end - first > title_heap[allocation].bytes) return;
    for (u64 entry = first; entry < last; entry += 8) {
        u64 target = ld64((const u8 *)entry);
        if (target && !title_callback_available(cpu, target)) return;
    }
    while (last > first) {
        last -= 8;
        u64 target = ld64((const u8 *)last);
        if (target && !title_callback_available(cpu, target)) return;
        st64(table + 8, last);
        if (target) (void)title_call_initializer(target);
        if (!title_guest_output(address, 24, 8) ||
            (u64)title_heap[allocation].pointer != first || ld64(table) != first ||
            ld64(table + 8) != last || ld64(table + 16) != end) return;
    }
    memset(table, 0, 24);
    Cpu release = {0};
    release.r[1] = first;
    title_free_import(&release);
    cpu->r[0] = 0;
}
