/* The same supervised RT_MULTI dispatcher is used by the paired diagnostic.
 * The worker can execute only these lifted fixture entry points. */
typedef struct {
    TitleTlsTemplate tls;
    u64 fixtureBase, normalEntry, loopEntry, exitEntry;
    u32 startGate;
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

    MetalCityBoundaryCase result = {0};
    TitleMemoryProbe notify = {probe->fixtureBase + TITLE_TLS_FIXTURE_CALLBACK,
        {probe->fixtureBase, 2, 0}, 3};
    if (!title_worker_call(&notify, 512, &result) ||
        result.outcome != METALCITY_BOUNDARY_RETURNED || ld32((const u8 *)tls.vector[0] + 4) != 2) {
        worker->outcome = result.outcome;
        goto cleanup;
    }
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
        u32 expected = result.outcome == METALCITY_BOUNDARY_THREAD_EXIT ? 2 : (u32)worker->argument;
        if (guest.crtErrno != worker->threadId || ld32((const u8 *)tls.vector[0] + 4) != expected) {
            worker->outcome = METALCITY_BOUNDARY_RUNTIME_TRAP;
            goto cleanup;
        }
        notify.arguments[1] = 3;
        if (title_worker_call(&notify, 512, &result) &&
            result.outcome == METALCITY_BOUNDARY_RETURNED && ld32((const u8 *)tls.vector[0] + 4) == 3)
            worker->notices |= 2;
        else worker->outcome = METALCITY_BOUNDARY_RUNTIME_TRAP;
    }

cleanup:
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

static TitleWorker *title_worker_from_lifted(TitleThreadContext *guest, TitleWorkerLaunch *launch,
                                           u8 *stack, u64 entry, u64 argument, u32 flags) {
    memset(stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
    rt_thread_init(guest->teb, stack, stack + TITLE_DIAGNOSTIC_STACK_BYTES);
    TitleMemoryProbe call = {launch->probe->fixtureBase + TITLE_THREAD_CREATE, {entry, argument, flags}, 3};
    MetalCityBoundaryCase result;
    title_worker_launch = launch;
    int ok = title_worker_call(&call, 512, &result);
    title_worker_launch = NULL;
    rt_thread_init(guest->teb, NULL, NULL);
    return ok && result.outcome == METALCITY_BOUNDARY_RETURNED && result.imports == 1 ?
        title_worker_handle(launch->session, result.status) : NULL;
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
    u32 expected = ld32(probe.tls.initial) + 2, saved_errno = guest->crtErrno;
    int status = 1;
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return status;
    if (title_worker_from_lifted(guest, &launch, stack, 1, 0, 0) || ld32(guest->teb + TITLE_TEB_ERROR) != 87)
        goto done;
    TitleWorker *first = title_worker_from_lifted(guest, &launch, stack, probe.normalEntry, 19, 0);
    TitleWorker *second = title_worker_from_lifted(guest, &launch, stack, probe.normalEntry, 23, 0x80000004u);
    if (!first || !second || !title_worker_started(first) ||
        title_worker_handle(&session, second->handle) != second ||
        title_worker_wait(second, 0) != TITLE_WORKER_WAIT_TIMEOUT ||
        title_worker_exit_code(second) != TITLE_WORKER_ACTIVE ||
        title_worker_resume(second) != 1 || title_worker_resume(second) != 0 ||
        !title_worker_started(second) || first->threadId == second->threadId) goto done;
    __atomic_store_n(&probe.startGate, 1, __ATOMIC_RELEASE);
    status = 2;
    if (title_worker_wait(first, 1000) || title_worker_wait(second, 1000) ||
        first->outcome != METALCITY_BOUNDARY_RETURNED || second->outcome != METALCITY_BOUNDARY_RETURNED ||
        title_worker_exit_code(first) != expected || title_worker_exit_code(second) != expected ||
        first->notices != 3 || second->notices != 3 || guest->crtErrno != saved_errno) goto done;
    u64 stale = first->handle;
    title_worker_close(first);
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
    if (title_worker_handle(&session, stale) || parked->handle != stale) goto done;
    status = 0;
done:
    title_workers_finish(&session);
    free(stack);
    for (unsigned i = 0; i < TITLE_WORKER_LIMIT; ++i)
        if (session.workers[i].handle) return 6;
    return status;
}
