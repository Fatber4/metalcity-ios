/* The fixture uses the same registry, import adapters, budgets and frame
 * restoration as a guest session. Only the synthetic PE is called. */
enum { TITLE_DIAGNOSTIC_STACK_BYTES = 65536 };
typedef struct { u64 base, mode; } TitleSehProbe;

static void title_reset_lifted_thread(void) {
    rt_cur = rt_run = NULL;
    rt_cur_imp = NULL;
    rt_cb_top = NULL;
    rt_frames = NULL;
    rt_from = rt_resume_va = rt_resume_ret_va = 0;
    rt_resume_call = 0;
    rt_mon_at = NULL;
    rt_mon_was = 0;
    title_seh_reset();
}

static u32 title_seh_probe_call(void *input) {
    const TitleSehProbe *probe = input;
    if (!title_boundary_stack_fits((u64)tl_lo, (u64)tl_hi, 0, 0, 1))
        title_seh_fail(TITLE_SEH_BAD_STACK);
    return (u32)rt_call_guest(probe->base + TITLE_SEH_FIXTURE_ENTRY, &probe->mode, 1, 0, NULL);
}

static void title_seh_probe_unresolved(Cpu *cpu, u64 address) {
    (void)cpu;
    (void)address;
    title_seh_fail(TITLE_SEH_UNSUPPORTED);
}

static int title_check_seh_fixture(TitleThreadContext *guest, u8 **buffer) {
    MetalCityTitleInspection report = {0};
    u32 cross = 0;
    unsigned tokens = n_imps;
    TitleSehProbe probe = {0};
    if (!register_image(&seh_image, 1 + TITLE_HAS_DEPENDENCY, buffer, &report, &probe.base) ||
        !inspect_imports(&seh_image, &report) || !bind_imports(&seh_image, NULL, &report, &cross) ||
        !verify_bound_slots(&seh_image, NULL, &report, &tokens) ||
        tokens != n_imps || report.bound != seh_image.importCount) return 0;
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return 0;
    static const struct { u32 mode, outcome, status; } cases[] = {
        {0, METALCITY_BOUNDARY_RETURNED, 41},
        {1, METALCITY_BOUNDARY_RETURNED, 78},
        {2, METALCITY_BOUNDARY_RETURNED, 89},
        {3, METALCITY_BOUNDARY_EXCEPTION, TITLE_SEH_INVALID_DISPOSITION},
        {4, METALCITY_BOUNDARY_EXCEPTION, TITLE_SEH_NONCONTINUABLE_FAILURE},
        {5, METALCITY_BOUNDARY_EXCEPTION, TITLE_SEH_INVALID_TARGET},
        {6, METALCITY_BOUNDARY_RETURNED, 41},
        {7, METALCITY_BOUNDARY_BUDGET, 0},
        {8, METALCITY_BOUNDARY_EXCEPTION, TITLE_SEH_INVALID_PARAMETER},
        {9, METALCITY_BOUNDARY_EXCEPTION, 0xe1230101u},
        {0, METALCITY_BOUNDARY_RETURNED, 41},
    };
    int observed = 1;
    for (unsigned index = 0; index < sizeof cases / sizeof *cases; ++index) {
        memset(stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
        rt_thread_init(guest->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
        probe.mode = cases[index].mode;
        MetalCityBoundaryCase result;
        rt_set_fallback(title_seh_probe_unresolved);
        int ran = title_boundary_run(title_seh_probe_call, &probe, 512, &result);
        rt_set_fallback(NULL);
        title_reset_lifted_thread();
        rt_thread_init(guest->teb, NULL, NULL);
        if (!ran || result.outcome != cases[index].outcome || result.status != cases[index].status || !result.checks) {
            observed = (int)index + 2;
            break;
        }
    }
    free(stack);
    return observed;
}

typedef struct { u64 address, arguments[3]; u32 count; } TitleMemoryProbe;

static u32 title_memory_probe_call(void *input) {
    const TitleMemoryProbe *probe = input;
    return (u32)rt_call_guest(probe->address, probe->arguments, probe->count, 0, NULL);
}

static unsigned title_guest_slots(void) {
    unsigned slots = title_crt_exit.count + (title_crt_exit.running != 0) +
                     title_crt_quick_exit.count + (title_crt_quick_exit.running != 0);
    for (unsigned i = 0; i < TITLE_FLS_SLOTS; ++i) slots += title_fls_slots[i].used != 0;
    for (unsigned i = 0; i < TITLE_CS_LIMIT; ++i) slots += title_critical[i].address != NULL;
    for (unsigned i = 0; i < TITLE_EVENT_LIMIT; ++i) slots += title_events[i].handle != 0;
    slots += __atomic_load_n(&title_locale_owner, __ATOMIC_RELAXED) != 0;
    for (unsigned i = 0; i < TITLE_MODULE_LIMIT; ++i) slots += title_module_references[i] != 0;
    return slots;
}

static int title_check_memory_fixture(TitleThreadContext *guest) {
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return 1;
    u8 *backing = *seh_image.unit->img;
    u8 *snapshot = malloc(seh_image.size);
    if (!snapshot) {
        free(stack);
        return 1;
    }
    memcpy(snapshot, backing, seh_image.size);
    TitleMemoryProbe probe = {
        (u64)backing + TITLE_MEMORY_FIXTURE_ENTRY, {0, (u64)*primary_image.unit->img}, 2
    };
    static const struct { u32 mode, outcome, status; } cases[] = {
        {1, METALCITY_BOUNDARY_MEMORY, TITLE_MEMORY_READ},
        {2, METALCITY_BOUNDARY_MEMORY, TITLE_MEMORY_WRITE},
        {3, METALCITY_BOUNDARY_MEMORY, TITLE_MEMORY_WRITE},
        {4, METALCITY_BOUNDARY_MEMORY, TITLE_MEMORY_READ_WRITE},
        {5, METALCITY_BOUNDARY_TERMINATED, 73},
        {6, METALCITY_BOUNDARY_BUDGET, 0},
        {7, METALCITY_BOUNDARY_EXCEPTION, 0xe1230103u},
        {8, METALCITY_BOUNDARY_MEMORY, TITLE_MEMORY_READ},
        {0, METALCITY_BOUNDARY_RETURNED, 41},
    };
    int failure = 0;
    for (unsigned i = 0; i < sizeof cases / sizeof *cases; ++i) {
        memset(stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
        rt_thread_init(guest->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
        probe.arguments[0] = cases[i].mode;
        title_memory = (TitleMemoryReport){0};
        MetalCityBoundaryCase result;
        int ran = title_boundary_run(title_memory_probe_call, &probe, 512, &result);
        unsigned acquired = title_guest_slots();
        u32 heapBytes = title_heap_bytes;
        title_reset_lifted_thread();
        reset_guest_services();
        title_teb_initialize(guest->teb, title_process_id(), 1);
        guest->crtErrno = 0;
        rt_thread_init(guest->teb, NULL, NULL);
        memcpy(backing, snapshot, seh_image.size);
        if (!ran || result.outcome != cases[i].outcome || result.status != cases[i].status ||
            !result.checks || !result.imports || !title_memory.checks ||
            (cases[i].mode && (acquired != 3 || heapBytes != 16)) ||
            title_guest_slots() || title_heap_bytes) {
            failure = (int)i + 1;
            break;
        }
    }
    free(snapshot);
    free(stack);
    return failure;
}

static int title_check_tls_fixture(TitleThreadContext *guest) {
    TitleThreadContext peer = {0};
    TitleTlsThread thread = {0}, sibling = {0};
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return 0;
    /* A fixed four-byte image prefix covers copied bytes, alignment and
     * the zero tail. The fixture returns the first two 32-bit words. */
    const TitleTlsTemplate fixture = {*primary_image.unit->img, 4, 4, 64};
    const TitleTlsTemplate malformed[] = {fixture, {NULL, 4, 4, 64}};
    u32 initial = ld32(fixture.initial);
    title_teb_initialize(peer.teb, title_process_id(), 2);
    int ok = !title_tls_install(&thread, guest->teb, malformed, 2) &&
             !thread.count && !ld64(guest->teb + TITLE_TLS_TEB_VECTOR) &&
             title_tls_install(&thread, guest->teb, &fixture, 1) &&
             title_tls_install(&sibling, peer.teb, &fixture, 1);
    static const u32 arguments[] = {19, 3, 0};
    const u32 expected[] = {initial + 1, initial + 2, initial + 19};
    for (unsigned i = 0; ok && i < sizeof arguments / sizeof *arguments; ++i) {
        TitleThreadContext *active = i == 1 ? &peer : guest;
        title_session_tls = i == 1 ? &sibling : &thread;
        title_session_teb = active->teb;
        title_session_context = active;
        memset(stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
        rt_thread_init(active->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
        MetalCityBoundaryCase result;
        if (i < 2) {
            u64 image = (u64)*seh_image.unit->img;
            TitleMemoryProbe notify = {image + TITLE_TLS_FIXTURE_CALLBACK, {image, i + 1, 0}, 3};
            ok = !ld32((const u8 *)title_session_tls->vector[0] + 4) &&
                 title_boundary_run(title_memory_probe_call, &notify, 512, &result) &&
                 result.outcome == METALCITY_BOUNDARY_RETURNED;
            title_reset_lifted_thread();
            if (!ok) break;
        }
        TitleMemoryProbe call = {
            (u64)*seh_image.unit->img + TITLE_TLS_FIXTURE_ENTRY, {arguments[i]}, 1
        };
        ok = title_boundary_run(title_memory_probe_call, &call, 512, &result) &&
             result.outcome == METALCITY_BOUNDARY_RETURNED && result.status == expected[i] &&
             thread.vector[0] != sibling.vector[0] && !(title_session_tls->vector[0] & 63);
        title_reset_lifted_thread();
    }
    title_session_tls = NULL;
    title_session_teb = guest->teb;
    title_session_context = guest;
    rt_thread_init(guest->teb, NULL, NULL);
    title_tls_release(&sibling, peer.teb);
    title_tls_release(&thread, guest->teb);
    free(stack);
    return ok && !thread.count && !sibling.count;
}
