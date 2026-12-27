/* Process filter state adapted from BareMetalVI-iOS native/seh/dispatch.rs.
 * The top-level handler receives guest-owned Win64 EXCEPTION_POINTERS. */
enum { TITLE_EXCEPTION_RECORD_BYTES = 0x98 };
static u64 title_unhandled_filter;
static int title_running_filter;
static u32 title_call_exception_filter(u64 target, u64 pointers);

static void title_exception_filters_reset(void) {
    title_unhandled_filter = 0;
    title_running_filter = 0;
}

static void title_set_unhandled_filter_import(Cpu *cpu) {
    u64 filter = cpu->r[1];
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    if (filter && !title_callback_available(cpu, filter)) {
        title_error(cpu, 87);
        return;
    }
    cpu->r[0] = title_unhandled_filter;
    title_unhandled_filter = filter;
}

/* The bounded process has no debugger or error dialog. A filter may call
 * UnhandledExceptionFilter itself, in which case the default applies. */
static void title_unhandled_exception_filter_import(Cpu *cpu) {
    cpu->r[0] = 0;
    u64 pointers = cpu->r[1];
    if (!title_active_teb(cpu) || pointers % 8 ||
        !title_access(pointers, 16, 0x40000000, 0x20000000)) return;
    u64 record = ld64((const void *)pointers);
    u64 context = ld64((const u8 *)pointers + 8);
    if (record % 8 || context % 16 ||
        !title_access(record, TITLE_EXCEPTION_RECORD_BYTES, 0x40000000, 0x20000000) ||
        !title_access(context, TITLE_CONTEXT_BYTES, 0xc0000000, 0x20000000)) return;
    if (ld32((const u8 *)record + 24) > 15) return;
    u64 filter = title_unhandled_filter;
    cpu->r[0] = 1; /* EXCEPTION_EXECUTE_HANDLER for the headless default. */
    if (!filter || title_running_filter) return;
    if (!title_callback_available(cpu, filter)) {
        cpu->r[0] = 0;
        return;
    }
    title_running_filter = 1;
    u32 disposition = title_call_exception_filter(filter, pointers);
    title_running_filter = 0;
    if (disposition == UINT32_MAX || disposition == 1) cpu->r[0] = disposition;
}
