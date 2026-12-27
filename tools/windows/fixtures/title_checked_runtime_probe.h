/* Run the actual IAT adapters with an owned Win64 stack. No lifted title
 * function is invoked. The synthetic lifted-image diagnostic runs separately. */
typedef struct {
    Cpu cpu;
    u32 kind;
} TitleRuntimeProbe;

static u32 title_probe_import(void *input) {
    TitleRuntimeProbe *probe = input;
    const RtImport import = {.name = title_import_adapters[probe->kind].name,
                             .raw = title_import_adapters[probe->kind].handler};
    import_call(&probe->cpu, &import);
    return (u32)probe->cpu.r[0];
}

static int title_probe_call(TitleRuntimeProbe *probe, u32 outcome, u32 status) {
    MetalCityBoundaryCase result;
    Cpu *saved = rt_cur;
    const RtImport *savedImport = rt_cur_imp;
    int ran = title_boundary_run(title_probe_import, probe, 256, &result);
    rt_cur = saved;
    rt_cur_imp = savedImport;
    return ran && result.outcome == outcome && result.status == status;
}

static int title_probe_unwind(void) {
    /* A synthetic non-leaf frame, 32-byte allocation and a return slot.
     * Exercise both unwind versions, then ensure malformed data is rejected. */
    u8 image[256] = {0};
    const TitleRuntimeFunction entry = {16, 32, 128};
    const u8 record[] = {1, 4, 1, 0, 4, 0x32, 0, 0};
    memcpy(image + entry.unwind, record, sizeof record);
    _Alignas(16) u8 context[TITLE_CONTEXT_BYTES] = {0};
    TitleFrameResult frame = {0};
    u64 stack[8] = {0, 0, 0, 0, (u64)(image + 48)};
    for (unsigned version = 1; version <= 3; ++version) {
        image[entry.unwind] = (u8)version;
        st64(context + TITLE_CONTEXT_GPR + 4 * sizeof(u64), (u64)stack);
        st64(context + TITLE_CONTEXT_RIP, (u64)(image + 24));
        int passed = metalcity_virtual_unwind(0, image, sizeof image, 24, &entry,
                                              stack, 8, context, &frame);
        if (version == 3)
            return !passed && ld64(context + TITLE_CONTEXT_RIP) == (u64)(image + 24);
        if (!passed || frame.handler || frame.handlerData || frame.frame != (u64)stack ||
            ld64(context + TITLE_CONTEXT_RIP) != stack[4] ||
            ld64(context + TITLE_CONTEXT_GPR + 4 * sizeof(u64)) != (u64)(stack + 5)) return 0;
    }
    return 0;
}

static int title_check_runtime_adapters(TitleThreadContext *guest) {
    _Alignas(16) u8 stack[512] = {0};
    rt_thread_init(guest->teb, stack, stack + sizeof stack);
    TitleRuntimeProbe probe = {0};
    Cpu *cpu = &probe.cpu;
    cpu->gs_base = (u64)guest->teb;
    probe.kind = TITLE_IMPORT_SECURE_FORMAT;
    cpu->r[4] = (u64)stack;
    cpu->r[2] = (u64)(stack + 64);
    cpu->r[8] = 32;
    cpu->r[9] = (u64)(stack + 128);
    st64(stack + 48, (u64)(stack + 192));
    memcpy(stack + 128, "%ld %.1f %s", sizeof "%ld %.1f %s");
    st64(stack + 192, 0xabcdef01fffffff9ull);
    st64(stack + 200, 0x4004000000000000ull);
    st64(stack + 208, (u64)(stack + 240));
    memcpy(stack + 240, "guest", sizeof "guest");
    int valid = title_probe_call(&probe, METALCITY_BOUNDARY_RETURNED, 12) &&
                !strcmp((const char *)stack + 64, "-7 2.5 guest") && !guest->crtErrno;
    cpu->r[4] = (u64)stack;
    cpu->r[8] = 4;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_RETURNED, UINT32_MAX) &&
             !stack[64] && guest->crtErrno == 34;
    cpu->r[4] = (u64)stack;
    cpu->r[8] = 32;
    st64(stack + 208, UINT64_MAX);
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_RETURNED, UINT32_MAX) &&
             !stack[64] && guest->crtErrno == 22;
    cpu->r[4] = (u64)stack;
    probe.kind = TITLE_IMPORT_SEH_FILTER_DLL;
    cpu->r[1] = 0xe06d7363u;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_RETURNED, 0);
    cpu->r[4] = (u64)stack;
    probe.kind = TITLE_IMPORT_TERMINATE_PROCESS;
    cpu->r[1] = 1;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_RETURNED, 0) &&
             ld32(guest->teb + TITLE_TEB_ERROR) == 6;
    cpu->r[4] = (u64)stack;
    cpu->r[1] = UINT64_MAX;
    cpu->r[2] = 42;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_TERMINATED, 42);
    probe.kind = TITLE_IMPORT_ABORT;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_ABORTED, 3);
    probe.kind = TITLE_IMPORT_TERMINATE;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_CPP_TERMINATED, 3);
    probe.kind = TITLE_IMPORT_VIRTUAL_UNWIND;
    cpu->r[2] = 0;
    valid &= title_probe_call(&probe, METALCITY_BOUNDARY_RUNTIME_TRAP, 0) && title_probe_unwind();
    rt_thread_init(guest->teb, NULL, NULL);
    return valid;
}
