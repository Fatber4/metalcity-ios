/* The same supervised RT_MULTI dispatcher is used by the paired diagnostic.
 * The worker can execute only these lifted fixture entry points. */
typedef struct {
    TitleTlsTemplate tls;
    u64 fixtureBase, normalEntry, loopEntry, exitEntry;
    u32 startGate;
    u32 flsSlot;
} TitleWorkerProbe;

typedef struct {
    TitleWorkers *session;
    TitleWorkerProbe *probe;
} TitleWorkerLaunch;

static _Thread_local TitleWorkerLaunch *title_worker_launch;

static int title_worker_call(TitleMemoryProbe *call, u32 checks, MetalCityBoundaryCase *result) {
    int ok = title_boundary_run(title_memory_probe_call, call, checks, result);
    title_reset_lifted_thread();
    return ok;
}

static int title_worker_drain_fls(u8 *teb) {
    /* A destructor may set another value. Follow the upstream bounded
     * pass model while supervising each call separately. */
    for (unsigned pass = 0; pass < 4; ++pass) {
        int ran = 0;
        for (unsigned slot = 0; slot < TITLE_FLS_SLOTS; ++slot) {
            u64 value = 0, target = title_fls_take_exit(teb, slot, &value);
            if (!target) continue;
            TitleMemoryProbe call = {target, {value}, 1};
            MetalCityBoundaryCase result;
            if (!title_worker_call(&call, 512, &result) ||
                result.outcome != METALCITY_BOUNDARY_RETURNED) return 0;
            ran = 1;
        }
        if (!ran) return 1;
    }
    return 0;
}

static int title_worker_notify(u64 image, u32 reason, u32 tlsRVA, u32 dllMainRVA, const u8 *state) {
    /* As in native/run.rs, attach calls TLS before DllMain and detach
     * reverses the order. The test's TLS block records each transition. */
    const u32 targets[] = {reason == 2 ? tlsRVA : dllMainRVA, reason == 2 ? dllMainRVA : tlsRVA};
    const u32 expected[] = {reason == 2 ? 2 : 13, reason == 2 ? 12 : 3};
    for (unsigned i = 0; i < 2; ++i) {
        TitleMemoryProbe call = {image + targets[i], {image, reason, 0}, 3};
        MetalCityBoundaryCase result;
        if (!title_worker_call(&call, 512, &result) ||
            result.outcome != METALCITY_BOUNDARY_RETURNED || ld32(state) != expected[i]) return 0;
    }
    return 1;
}

static void title_worker_probe_body(TitleWorker *worker) {
    TitleWorkerProbe *probe = worker->context;
    TitleThreadContext guest = {0};
    TitleTlsThread tls = {0};
    u8 *stack = calloc(1, worker->stackBytes);
    worker->outcome = METALCITY_BOUNDARY_RUNTIME_TRAP;
    if (!stack || (worker->guestStart != probe->normalEntry &&
        worker->guestStart != probe->loopEntry && worker->guestStart != probe->exitEntry)) {
        free(stack);
        return;
    }

    title_teb_initialize(guest.teb, title_process_id(), worker->threadId);
    title_session_teb = guest.teb;
    title_session_context = &guest;
    rt_thread_init(guest.teb, stack, stack + worker->stackBytes);
    st64(guest.teb + 8, (u64)tl_hi);
    st64(guest.teb + 16, (u64)tl_lo);
    title_session_tls = &tls;
    title_boundary_cancel = &worker->cancel;
    if (!title_tls_install(&tls, guest.teb, &probe->tls, 1)) goto cleanup;
    Cpu fls = {.gs_base = (u64)guest.teb};
    fls.r[1] = probe->flsSlot;
    fls.r[2] = worker->threadId;
    title_fls_set_import(&fls);
    if (fls.r[0] != 1) goto cleanup;

    MetalCityBoundaryCase result = {0};
    const u8 *noticeState = (const u8 *)tls.vector[0] + 4;
    if (!title_worker_notify(probe->fixtureBase, 2, TITLE_TLS_FIXTURE_CALLBACK,
                             TITLE_THREAD_DLLMAIN, noticeState)) goto cleanup;
    worker->notices = 1;
    guest.crtErrno = worker->threadId;
    __atomic_store_n(&worker->started, 1, __ATOMIC_RELEASE);
    while (!__atomic_load_n(&probe->startGate, __ATOMIC_ACQUIRE) &&
           !__atomic_load_n(&worker->cancel, __ATOMIC_ACQUIRE)) title_sync_pause();

    TitleMemoryProbe call = {worker->guestStart, {worker->argument}, 1};
    if (!title_worker_call(&call, 512, &result)) goto cleanup;
    worker->outcome = result.outcome;
    worker->exitCode = result.status;
    if (result.outcome == METALCITY_BOUNDARY_RETURNED || result.outcome == METALCITY_BOUNDARY_THREAD_EXIT) {
        u32 expected = result.outcome == METALCITY_BOUNDARY_THREAD_EXIT ? 12 : (u32)worker->argument;
        if (guest.crtErrno != worker->threadId || ld32(noticeState) != expected) {
            worker->outcome = METALCITY_BOUNDARY_RUNTIME_TRAP;
            goto cleanup;
        }
        if (!title_worker_notify(probe->fixtureBase, 3, TITLE_TLS_FIXTURE_CALLBACK,
                                 TITLE_THREAD_DLLMAIN, noticeState) ||
            !title_worker_drain_fls(guest.teb) ||
            ld32(noticeState) != 65536 + worker->threadId)
            worker->outcome = METALCITY_BOUNDARY_RUNTIME_TRAP;
        else worker->notices |= 2;
    }

cleanup:
    title_fls_discard_thread(guest.teb);
    title_boundary_cancel = NULL;
    title_tls_release(&tls, guest.teb);
    title_session_tls = NULL;
    rt_thread_init(NULL, NULL, NULL);
    title_session_teb = NULL;
    title_session_context = NULL;
    free(stack);
}

static void title_worker_create_call(Cpu *cpu, int crt) {
    u64 flags, id_address, stack = crt ? (u32)cpu->r[2] : cpu->r[2], entry = cpu->r[8];
    TitleWorkerLaunch *launch = title_worker_launch;
    u32 error = 87;
    cpu->r[0] = 0;
    if (launch && title_active_teb(cpu) && !cpu->r[1] && stack <= 4 * TITLE_DIAGNOSTIC_STACK_BYTES &&
        title_win64_stack_argument(cpu, 4, (u64)tl_lo, (u64)tl_hi, &flags) && !(flags & ~4ull) &&
        title_win64_stack_argument(cpu, 5, (u64)tl_lo, (u64)tl_hi, &id_address) &&
        title_callback_available(cpu, entry) &&
        (entry == launch->probe->normalEntry || entry == launch->probe->loopEntry ||
         entry == launch->probe->exitEntry)) {
        u8 *id = id_address ? title_guest_output(id_address, 4, 4) : NULL;
        if (!id_address || id) {
            u32 bytes = stack < TITLE_DIAGNOSTIC_STACK_BYTES ? TITLE_DIAGNOSTIC_STACK_BYTES : (u32)stack;
            bytes = (bytes + 15u) & ~15u;
            TitleWorker *worker = title_worker_start(launch->session, title_worker_probe_body,
                launch->probe, entry, cpu->r[9], bytes, flags != 0);
            if (worker) {
                if (id) st32(id, worker->threadId);
                cpu->r[0] = worker->handle;
                return;
            }
            error = 8;
        }
    }
    title_error(cpu, error);
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (crt && thread) thread->crtErrno = error == 8 ? 12 : 22;
}

static void title_worker_create_import(Cpu *cpu) { title_worker_create_call(cpu, 0); }
static void title_worker_begin_crt_import(Cpu *cpu) { title_worker_create_call(cpu, 1); }
static void title_worker_end_crt_import(Cpu *cpu) {
    if (title_boundary_cancel && title_active_teb(cpu))
        title_boundary_stop(METALCITY_BOUNDARY_THREAD_EXIT, (u32)cpu->r[1]);
    rt_trap("_endthreadex requires a supervised guest worker");
}

static TitleWorker *title_worker_lookup(Cpu *cpu) {
    TitleWorker *worker = title_worker_launch && title_active_teb(cpu) ?
        title_worker_handle(title_worker_launch->session, cpu->r[1]) : NULL;
    if (!worker) title_error(cpu, 6);
    return worker;
}

static void title_worker_resume_import(Cpu *cpu) {
    TitleWorker *worker = title_worker_lookup(cpu);
    cpu->r[0] = worker ? title_worker_resume(worker) : UINT32_MAX;
}

static void title_worker_wait_import(Cpu *cpu) {
    TitleWorker *worker = title_worker_lookup(cpu);
    u32 milliseconds = (u32)cpu->r[2];
    cpu->r[0] = UINT32_MAX;
    if (!worker) return;
    if (milliseconds > 1000) { title_error(cpu, 50); return; }
    cpu->r[0] = title_worker_wait(worker, milliseconds);
}

static void title_worker_exit_code_import(Cpu *cpu) {
    TitleWorker *worker = title_worker_lookup(cpu);
    cpu->r[0] = 0;
    if (!worker) return;
    u8 *out = title_guest_output(cpu->r[2], 4, 4);
    if (!out) { title_error(cpu, 87); return; }
    st32(out, title_worker_exit_code(worker));
    cpu->r[0] = 1;
}

static void title_worker_close_import(Cpu *cpu) {
    TitleWorker *worker = title_worker_lookup(cpu);
    cpu->r[0] = worker != NULL;
    if (worker) title_worker_close(worker);
}

static u32 title_worker_parent_call(TitleThreadContext *guest, TitleWorkerLaunch *launch,
                                    u8 *stack, TitleMemoryProbe *call) {
    memset(stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
    rt_thread_init(guest->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
    MetalCityBoundaryCase result;
    title_worker_launch = launch;
    int ok = title_worker_call(call, 512, &result);
    title_worker_launch = NULL;
    rt_thread_init(guest->teb, NULL, NULL);
    return ok && result.outcome == METALCITY_BOUNDARY_RETURNED && result.imports == 1 ?
        result.status : UINT32_MAX;
}

static TitleWorker *title_worker_from_lifted(TitleThreadContext *guest, TitleWorkerLaunch *launch,
                                           u8 *stack, u64 entry, u64 argument, u32 flags) {
    TitleMemoryProbe call = {launch->probe->fixtureBase + TITLE_THREAD_CREATE, {entry, argument, flags}, 3};
    u32 handle = title_worker_parent_call(guest, launch, stack, &call);
    return title_worker_handle(launch->session, handle);
}

enum { WORKER_OP_RESUME, WORKER_OP_WAIT, WORKER_OP_EXIT_CODE, WORKER_OP_CLOSE };

static u32 title_worker_handle_from_lifted(TitleThreadContext *guest, TitleWorkerLaunch *launch,
                                           u8 *stack, u64 handle, u32 operation, u32 arg) {
    TitleMemoryProbe call = {launch->probe->fixtureBase + TITLE_THREAD_HANDLE, {handle, operation, arg}, 3};
    return title_worker_parent_call(guest, launch, stack, &call);
}
static int title_worker_started(const TitleWorker *worker) {
    u64 deadline = title_sync_deadline(1000);
    while (!__atomic_load_n(&worker->started, __ATOMIC_ACQUIRE)) {
        if (__atomic_load_n(&worker->done, __ATOMIC_ACQUIRE) || title_monotonic_ns() >= deadline) return 0;
        title_sync_pause();
    }
    return 1;
}

static int title_check_workers(TitleThreadContext *guest) {
    u64 image = (u64)*seh_image.unit->img;
    TitleWorkerProbe probe = {{*primary_image.unit->img, 4, 4, 64}, image,
        image + TITLE_TLS_FIXTURE_ENTRY, image + TITLE_THREAD_LOOP, image + TITLE_THREAD_EXIT};
    TitleWorkers session = {0};
    TitleWorkerLaunch launch = {&session, &probe};
    u32 expected = ld32(probe.tls.initial) + 12, saved_errno = guest->crtErrno;
    int status = 1;
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return status;
    probe.flsSlot = title_fls_reserve(image + TITLE_THREAD_FLS_DESTRUCTOR);
    if (probe.flsSlot == UINT32_MAX) { free(stack); return status; }
    if (title_worker_from_lifted(guest, &launch, stack, 1, 0, 0) || ld32(guest->teb + TITLE_TEB_ERROR) != 87)
        goto done;
    TitleWorker *first = title_worker_from_lifted(guest, &launch, stack, probe.normalEntry, 19, 0);
    TitleWorker *second = title_worker_from_lifted(guest, &launch, stack, probe.normalEntry, 23, 0x80000004u);
    if (!first || !second || !title_worker_started(first) ||
        title_worker_handle(&session, second->handle) != second ||
        title_worker_handle_from_lifted(guest, &launch, stack, second->handle,
            WORKER_OP_WAIT, 0) != TITLE_WORKER_WAIT_TIMEOUT ||
        title_worker_handle_from_lifted(guest, &launch, stack, second->handle,
            WORKER_OP_EXIT_CODE, 0) != TITLE_WORKER_ACTIVE ||
        title_worker_handle_from_lifted(guest, &launch, stack, second->handle, WORKER_OP_RESUME, 0) != 1 ||
        title_worker_handle_from_lifted(guest, &launch, stack, second->handle, WORKER_OP_RESUME, 0) != 0 ||
        !title_worker_started(second) || first->threadId == second->threadId ||
        first->imageIndex != second->imageIndex || title_worker_image_pins[first->imageIndex] != 2) goto done;
    __atomic_store_n(&probe.startGate, 1, __ATOMIC_RELEASE);
    status = 2;
    if (title_worker_handle_from_lifted(guest, &launch, stack, first->handle, WORKER_OP_WAIT, 1000) ||
        title_worker_handle_from_lifted(guest, &launch, stack, second->handle, WORKER_OP_WAIT, 1000) ||
        first->outcome != METALCITY_BOUNDARY_RETURNED || second->outcome != METALCITY_BOUNDARY_RETURNED ||
        title_worker_exit_code(first) != expected || title_worker_exit_code(second) != expected ||
        first->notices != 3 || second->notices != 3 || guest->crtErrno != saved_errno) goto done;
    u64 stale = first->handle;
    if (title_worker_handle_from_lifted(guest, &launch, stack, stale, WORKER_OP_CLOSE, 0) != 1 ||
        title_worker_handle_from_lifted(guest, &launch, stack, stale, WORKER_OP_WAIT, 0) != UINT32_MAX ||
        ld32(guest->teb + TITLE_TEB_ERROR) != 6) goto done;
    title_worker_close(second);
    if (title_worker_handle(&session, stale) || first->handle || second->handle) goto done;
    TitleWorker *exit = title_worker_from_lifted(guest, &launch, stack, probe.exitEntry, 73, 0x80000000u);
    if (!exit || title_worker_wait(exit, 1000) || exit->outcome != METALCITY_BOUNDARY_THREAD_EXIT ||
        title_worker_exit_code(exit) != 73 || exit->notices != 3) goto done;
    title_worker_close(exit);

    status = 3;
    TitleWorker *fault = title_worker_start(&session, title_worker_probe_body, &probe, probe.loopEntry,
                                           1, TITLE_DIAGNOSTIC_STACK_BYTES, 0);
    if (!fault || fault->handle == stale || title_worker_wait(fault, 1000) ||
        fault->outcome != METALCITY_BOUNDARY_BUDGET || fault->notices != 1) goto done;
    title_worker_close(fault);
    __atomic_store_n(&probe.startGate, 0, __ATOMIC_RELEASE);
    status = 4;
    TitleWorker *cancel = title_worker_start(&session, title_worker_probe_body, &probe, probe.loopEntry,
                                            1, TITLE_DIAGNOSTIC_STACK_BYTES, 0);
    if (!cancel || !title_worker_started(cancel)) goto done;
    __atomic_store_n(&cancel->cancel, 1, __ATOMIC_RELEASE);
    if (title_worker_wait(cancel, 1000) || cancel->outcome != METALCITY_BOUNDARY_THREAD_CANCELLED ||
        cancel->notices != 1) goto done;
    title_worker_close(cancel);

    status = 5;
    TitleWorker *parked = title_worker_start(&session, title_worker_probe_body, &probe, probe.normalEntry,
                                            42, TITLE_DIAGNOSTIC_STACK_BYTES, 1);
    if (!parked) goto done;
    stale = parked->handle;
    title_worker_close(parked);
    if (title_worker_handle(&session, stale) || parked->handle != stale ||
        title_worker_image_pins[parked->imageIndex] != 1) goto done;
    status = 6;
    rt_thread_init(guest->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
    TitleMemoryProbe assert_call = {image + TITLE_CRT_ASSERT, {0}, 0};
    MetalCityBoundaryCase assertion;
    if (title_worker_call(&assert_call, 512, &assertion) &&
        assertion.outcome == METALCITY_BOUNDARY_ABORTED &&
        assertion.status == 3 && assertion.imports == 1) status = 0;
    if (!status) {
        TitleMemoryProbe quick = {image + TITLE_CRT_QUICK, {0}, 1};
        for (u32 interrupted = 0; interrupted <= 1; ++interrupted) {
            quick.arguments[0] = 2 * interrupted;
            MetalCityBoundaryCase outcome, order;
            int ok = title_worker_call(&quick, 512, &outcome) &&
                     outcome.outcome == METALCITY_BOUNDARY_TERMINATED && outcome.status == 61 + interrupted &&
                     title_crt_exit.count == 1 && title_crt_quick_exit.count == interrupted &&
                     title_crt_quick_exit.running == interrupted;
            quick.arguments[0] = 1;
            ok = ok && title_worker_call(&quick, 512, &order) &&
                 order.outcome == METALCITY_BOUNDARY_RETURNED && order.status == (interrupted ? 0u : 2u);
            title_crt_exit_reset();
            if (!ok) { status = 7; break; }
        }
    }
    rt_thread_init(guest->teb, NULL, NULL);
done:
    title_workers_finish(&session);
    free(stack);
    memset(&title_fls_slots[probe.flsSlot], 0, sizeof title_fls_slots[probe.flsSlot]);
    for (unsigned i = 0; i < TITLE_FLS_CONTEXTS; ++i)
        if (title_fls_contexts[i].teb) return 6;
    for (unsigned i = 0; i < TITLE_MODULE_LIMIT; ++i)
        if (title_worker_image_pins[i]) return 6;
    return status;
}
