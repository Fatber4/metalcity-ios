/* Adapted from BareMetalVI-iOS host_posix/ucrt/runtime.rs. The checked
 * boundary replaces host termination and owns both callback lifetimes. */
static u64 title_invalid_parameter_handler;
static void title_call_invalid_parameter(u64, const u64 *);
static void title_crt_fast_fail(Cpu *, u32);
static int title_file_stack(const Cpu *, unsigned, u64 *);

static void title_set_invalid_handler(Cpu *cpu, int local) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = 0;
    if (!thread) return;
    u64 target = cpu->r[1];
    if (target && !title_callback_available(cpu, target)) {
        thread->crtErrno = 22;
        return;
    }
    u64 *handler = local ? &thread->invalidParameterHandler : &title_invalid_parameter_handler;
    cpu->r[0] = *handler;
    *handler = target;
}

static void title_set_invalid_parameter_handler_import(Cpu *cpu) { title_set_invalid_handler(cpu, 0); }
static void title_set_thread_local_invalid_parameter_handler_import(Cpu *cpu) { title_set_invalid_handler(cpu, 1); }
static void title_get_invalid_parameter_handler_import(Cpu *cpu) {
    cpu->r[0] = title_active_crt_context(cpu) ? title_invalid_parameter_handler : 0;
}
static void title_get_thread_local_invalid_parameter_handler_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = thread ? thread->invalidParameterHandler : 0;
}

static void title_invalid_parameter_error(Cpu *cpu, const u64 *arguments, int fatal, u32 error) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (!thread) {
        title_crt_fast_fail(cpu, 0xc0000409u);
        return;
    }
    thread->crtErrno = error;
    u64 handler = thread->invalidParameterHandler ? thread->invalidParameterHandler : title_invalid_parameter_handler;
    if (!handler || thread->inInvalidParameter || !title_callback_available(cpu, handler)) {
        title_crt_fast_fail(cpu, 0xc0000409u);
        return;
    }
    thread->inInvalidParameter = 1;
    title_call_invalid_parameter(handler, arguments);
    thread->inInvalidParameter = 0;
    if (fatal) title_crt_fast_fail(cpu, 0xc0000409u);
}

static void title_invalid_parameter(Cpu *cpu, const u64 *arguments, int fatal) {
    title_invalid_parameter_error(cpu, arguments, fatal, 22);
}

static void title_invalid_parameter_noinfo_import(Cpu *cpu) {
    const u64 arguments[5] = {0};
    title_invalid_parameter(cpu, arguments, 0);
}

static void title_invalid_parameter_noinfo_noreturn_import(Cpu *cpu) {
    const u64 arguments[5] = {0};
    title_invalid_parameter(cpu, arguments, 1);
}

static void title_invalid_parameter_import(Cpu *cpu) {
    u64 arguments[5] = {cpu->r[1], cpu->r[2], cpu->r[8], (u32)cpu->r[9], 0};
    if (!title_file_stack(cpu, 4, &arguments[4])) {
        title_crt_fast_fail(cpu, 0xc0000409u);
        return;
    }
    title_invalid_parameter(cpu, arguments, 0);
}

static void title_invoke_watson_import(Cpu *cpu) { title_crt_fast_fail(cpu, 0xc0000409u); }

static void title_get_errno_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    u8 *out = title_guest_output(cpu->r[1], 4, 4);
    cpu->r[0] = 22;
    if (thread && out) {
        st32(out, thread->crtErrno);
        cpu->r[0] = 0;
    }
}

static void title_set_errno_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = thread ? 0 : 22;
    if (thread) thread->crtErrno = (u32)cpu->r[1];
}
