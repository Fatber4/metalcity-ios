/* Bounded adaptation of host_posix/ucrt/runtime.rs::run_table. */
static int title_callback_available(const Cpu *cpu, u64 address);
static u32 title_call_initializer(u64 address);
enum { TITLE_INITIALIZER_LIMIT = 128 };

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
