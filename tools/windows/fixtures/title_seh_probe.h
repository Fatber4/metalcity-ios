/* The fixture uses the same registry, import adapters, budgets and frame
 * restoration as a guest session. Only the synthetic PE is called. */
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
    _Alignas(16) u8 stack[65536];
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
    for (unsigned index = 0; index < sizeof cases / sizeof *cases; ++index) {
        memset(stack, 0, sizeof stack);
        rt_thread_init(guest->teb, stack, stack + sizeof stack);
        probe.mode = cases[index].mode;
        MetalCityBoundaryCase result;
        rt_set_fallback(title_seh_probe_unresolved);
        int ran = title_boundary_run(title_seh_probe_call, &probe, 512, &result);
        rt_set_fallback(NULL);
        title_reset_lifted_thread();
        rt_thread_init(guest->teb, NULL, NULL);
        if (!ran || result.outcome != cases[index].outcome || result.status != cases[index].status || !result.checks)
            return (int)index + 2;
    }
    return 1;
}
