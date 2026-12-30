#include "title_attach_sequence.h"

/* Every stage uses the same pinned runtime registry and guest call boundary.
 * The manifest lists groups in dependency order. A failed supervisor scope
 * prevents further guest callbacks and leaves cleanup to the host. */
enum {
    TITLE_GROUP_IMPORTS = 1, TITLE_GROUP_DEPENDENCY = 2,
    TITLE_GROUP_METADATA = 3, TITLE_GROUP_TLS = 4,
    TITLE_GROUP_EXECUTABLE_SLICE = 5, TITLE_GROUP_PROCESS = 6,
};

typedef struct {
    TitleThreadContext *guest;
    MetalCityTitleGroupModule *rows;
    MetalCityTitleGroupReport *report;
    unsigned order[TITLE_MODULE_LIMIT];
    u8 *stack;
    u32 stackBytes;
} TitleGroupSession;

#if TITLE_PROCESS_ENABLED
static int title_group_stream_probe(Cpu *cpu, u8 *name, u8 *data, u8 *mode) {
    if (title_process_input_size < 64) return 0;
    memcpy(mode, "rb", 3);
    cpu->r[1] = (u64)name;
    cpu->r[2] = (u64)mode;
    title_fopen_import(cpu);
    u64 stream = cpu->r[0];
    if (!stream) return 0;

    cpu->r[1] = stream;
    cpu->r[2] = (u64)(int64_t)-64;
    cpu->r[8] = 2;
    title_fseeki64_import(cpu);
    int positioned = cpu->r[0] == 0;
    title_ftelli64_import(cpu);
    positioned = positioned && cpu->r[0] == title_process_input_size - 64;

    cpu->r[1] = (u64)data;
    cpu->r[2] = 8;
    cpu->r[8] = 8;
    cpu->r[9] = stream;
    title_fread_import(cpu);
    int matched = cpu->r[0] == 8 &&
        !memcmp(data, title_process_input + title_process_input_size - 64, 64);
    cpu->r[1] = stream;
    title_fclose_import(cpu);
    return positioned && matched && cpu->r[0] == 0;
}

static void title_group_storage_probe(TitleGroupSession *session) {
    MetalCityTitleStorageReport *report = title_files->report;
    u8 *stack = session->stack;
    memset(stack, 0, 512);
    rt_thread_init(session->guest->teb, stack, stack + session->stackBytes);
    st64(session->guest->teb + 8, (u64)tl_hi);
    st64(session->guest->teb + 16, (u64)tl_lo);
    Cpu cpu = {.gs_base = (u64)session->guest->teb};
    cpu.r[4] = (u64)stack;
    u8 *name = stack + 64, *data = stack + 320, *count = stack + 384;
    size_t width = strlen(groupmain_image.name) + 1;
    if (width <= 256) {
        memcpy(name, groupmain_image.name, width);
        cpu.r[1] = (u64)name;
        cpu.r[2] = 0x80000000u;
        st64(stack + 40, 3);
        title_create_file_a_import(&cpu);
        if (cpu.r[0] != UINT64_MAX) {
            u64 handle = cpu.r[0];
            cpu.r[1] = handle;
            cpu.r[2] = (u64)data;
            cpu.r[8] = 64;
            cpu.r[9] = (u64)count;
            st64(stack + 40, 0);
            title_read_file_import(&cpu);
            int matched = cpu.r[0] && ld32(count) == 64 && !memcmp(data, title_process_input, 64);
            title_close_file_import(&cpu);
            report->storageProbePassed = matched && cpu.r[0] &&
                title_group_stream_probe(&cpu, name, data, count + 4);
        }
    }
    session->guest->crtErrno = 0;
    report->storageProbeError = report->storageProbePassed ? 0 : (report->fileError ? report->fileError : 30);
    report->filesOpened = 0;
    report->filesClosed = 0;
    report->fileReads = 0;
    report->fileError = 0;
    rt_thread_init(session->guest->teb, NULL, NULL);
}

static void title_group_scratch_probe(TitleGroupSession *session, MetalCityTitleWritableReport *report) {
    u8 *stack = session->stack, *name = stack + 64, *mode = stack + 128, *data = stack + 160;
    rt_thread_init(session->guest->teb, stack, stack + session->stackBytes);
    st64(session->guest->teb + 8, (u64)tl_hi);
    st64(session->guest->teb + 16, (u64)tl_lo);
    Cpu cpu = {.gs_base = (u64)session->guest->teb};
    memcpy(name, "T:\\metalcity-check.bin", sizeof "T:\\metalcity-check.bin");
    memcpy(mode, "wb", 3);
    cpu.r[1] = (u64)name;
    cpu.r[2] = (u64)mode;
    title_fopen_import(&cpu);
    u64 stream = cpu.r[0];
    if (stream) {
        cpu.r[1] = stream;
        cpu.r[2] = 4097;
        title_fseeki64_import(&cpu);
        int positioned = cpu.r[0] == 0;
        memcpy(data, "MCIO", 4);
        cpu.r[1] = (u64)data;
        cpu.r[2] = 2;
        cpu.r[8] = 2;
        cpu.r[9] = stream;
        title_fwrite_import(&cpu);
        int wrote = cpu.r[0] == 2;
        cpu.r[1] = stream;
        title_fflush_import(&cpu);
        int flushed = cpu.r[0] == 0;
        title_fclose_import(&cpu);
        if (positioned && wrote && flushed && !cpu.r[0]) {
            memcpy(mode, "rb", 3);
            cpu.r[1] = (u64)name;
            cpu.r[2] = (u64)mode;
            title_fopen_import(&cpu);
            stream = cpu.r[0];
            if (stream) {
                cpu.r[1] = stream;
                cpu.r[2] = (u64)(int64_t)-4;
                cpu.r[8] = 2;
                title_fseeki64_import(&cpu);
                positioned = !cpu.r[0];
                memset(data, 0, 4);
                cpu.r[1] = (u64)data;
                cpu.r[2] = 1;
                cpu.r[8] = 4;
                cpu.r[9] = stream;
                title_fread_import(&cpu);
                int matched = cpu.r[0] == 4 && !memcmp(data, "MCIO", 4);
                cpu.r[1] = stream;
                title_fclose_import(&cpu);
                report->scratchProbePassed = positioned && matched && !cpu.r[0];
            }
        }
    }
    report->scratchProbeError = report->scratchProbePassed ? 0 :
        session->guest->crtErrno ? session->guest->crtErrno : 5;
    session->guest->crtErrno = 0;
    title_files->scratchWritten = 0;
    report->storage.filesOpened = report->storage.filesClosed = 0;
    report->storage.fileReads = report->storage.fileError = 0;
    rt_thread_init(session->guest->teb, NULL, NULL);
}

static void title_probe_dispatch(Cpu *cpu, u8 *frame, u64 token) {
    cpu->r[4] = (u64)frame;
    rt_dispatch(cpu, token);
}

static uint32_t title_group_interop_body(void *input) {
    TitleGroupSession *session = input;
    u8 *frame = session->stack + 256, *args = frame + 64, *fmt = args + 32, *output = fmt + 32;
    Cpu cpu = {.gs_base = (u64)session->guest->teb};
    u32 result = 0;
    u64 printf_token = host_token(TITLE_IMPORT_VSPRINTF);
    if (printf_token) {
        memcpy(fmt, "%d", 3);
        st64(args, 12345);
        st64(frame + 40, 0);
        st64(frame + 48, (u64)args);
        cpu.r[1] = 2;
        cpu.r[2] = (u64)output;
        cpu.r[8] = 4;
        cpu.r[9] = (u64)fmt;
        title_probe_dispatch(&cpu, frame, printf_token);
        if (cpu.r[0] == 5 && !memcmp(output, "123", 4)) result |= METALCITY_TITLE_PROBE_FORMAT;
    }

    u64 root_token = host_token(TITLE_IMPORT_SERIALIZE_ROOT_SIGNATURE);
    if (root_token) {
        u8 *desc = output + 32, *blob_slot = desc + 48;
        memset(desc, 0, 64);
        st32(desc, 2);
        cpu.r[1] = (u64)desc;
        cpu.r[2] = (u64)blob_slot;
        cpu.r[8] = (u64)blob_slot + 8;
        title_probe_dispatch(&cpu, frame, root_token);
        u64 blob = ld64(blob_slot);
        if (cpu.r[0] == 0 && !ld64(blob_slot + 8) &&
            title_root_access(blob, 8, 0x40000000u, 0)) {
            u64 table = ld64((const void *)blob);
            if (!title_root_access(table, 40, 0x40000000u, 0)) return result;
            cpu.r[1] = blob;
            title_probe_dispatch(&cpu, frame, ld64((const void *)(table + 24)));
            u64 bytes = cpu.r[0];
            cpu.r[1] = blob;
            title_probe_dispatch(&cpu, frame, ld64((const void *)(table + 32)));
            int matched = cpu.r[0] == 24 && title_root_access(bytes, 24, 0x40000000u, 0) &&
                ld32((const void *)bytes) == 2 && ld32((const u8 *)bytes + 8) == 24;
            cpu.r[1] = blob;
            title_probe_dispatch(&cpu, frame, ld64((const void *)(table + 16)));
            if (matched && cpu.r[0] == 0 && !title_root_access(bytes, 24, 0x40000000u, 0))
                result |= METALCITY_TITLE_PROBE_ROOT_BLOB;
        }
    }
    u64 query_token = host_token(TITLE_IMPORT_XMEM_VIRTUAL_QUERY);
    if (query_token) {
        u8 *info = output + 32;
        cpu.r[1] = UINT64_MAX;
        cpu.r[2] = (u64)*groupmain_image.unit->img;
        cpu.r[8] = (u64)info;
        title_probe_dispatch(&cpu, frame, query_token);
        if (cpu.r[0] == 1 && ld64(info) == (u64)*groupmain_image.unit->img &&
            ld64(info + 24) == groupmain_image.headers && ld32(info + 36) == 2)
            result |= METALCITY_TITLE_PROBE_XMEM_QUERY;
    }
    return result;
}

static u32 title_group_interop_probe(TitleGroupSession *session) {
    memset(session->stack, 0, 512);
    rt_thread_init(session->guest->teb, session->stack, session->stack + session->stackBytes);
    st64(session->guest->teb + 8, (u64)tl_hi);
    st64(session->guest->teb + 16, (u64)tl_lo);
    MetalCityBoundaryCase result;
    int ran = title_boundary_run(title_group_interop_body, session, 4096, &result);
    title_reset_lifted_thread();
    rt_thread_init(session->guest->teb, NULL, NULL);
    return ran && result.outcome == METALCITY_BOUNDARY_RETURNED ? result.status : 0;
}
#endif

static int title_group_invoke(TitleGroupSession *session, const TitleImage *image, u32 rva,
                              unsigned reason, int executable, MetalCityTitleAttachStage *stage) {
    memset(session->stack, 0, session->stackBytes);
    rt_thread_init(session->guest->teb, session->stack, session->stack + session->stackBytes);
    st64(session->guest->teb + 0x08, (u64)tl_hi);
    st64(session->guest->teb + 0x10, (u64)tl_lo);
    u64 base = (u64)*image->unit->img;
    TitleMemoryProbe call = {base + rva, {executable ? 0 : base, reason, 0}, executable ? 1 : 3};
    title_memory = (TitleMemoryReport){0};
    MetalCityBoundaryCase result = {0};
    u64 started = uptime();
    int ran = title_boundary_run(title_memory_probe_call, &call, 4096, &result);
    *stage = (MetalCityTitleAttachStage){
        uptime() - started, title_memory.checks, title_memory.address, title_memory.width,
        rva, result.outcome, result.status, result.checks, result.imports,
        title_memory.access, title_memory.unit, title_memory.line
    };
    title_reset_lifted_thread();
    rt_thread_init(session->guest->teb, NULL, NULL);
    return ran && result.outcome == METALCITY_BOUNDARY_RETURNED;
}

static int title_group_call(TitleGroupSession *session, const TitleImage *image, u32 rva,
                            unsigned reason, MetalCityTitleAttachStage *stage) {
    return title_group_invoke(session, image, rva, reason, 0, stage);
}

static enum TitleAttachResult title_group_transition(void *raw, unsigned position,
                                                      enum TitleAttachReason reason) {
    TitleGroupSession *session = raw;
    unsigned index = session->order[position];
    const TitleImage *image = startup_images[index];
    const TitleGroupPlan *plan = &startup_plans[index];
    MetalCityTitleGroupModule *row = &session->rows[index];
    MetalCityTitleAttachStage *stage = reason == TITLE_PROCESS_ATTACH ? &row->attach : &row->detach;
    if (reason == TITLE_PROCESS_ATTACH) title_group_callable |= 1u << index;
    if (reason == TITLE_PROCESS_DETACH && image->liftedEntryRVA &&
        !title_group_call(session, image, image->liftedEntryRVA, reason, stage)) return TITLE_STOPPED;
    for (unsigned i = 0; i < plan->callbackCount; ++i) {
        MetalCityTitleAttachStage callback;
        if (!title_group_call(session, image, plan->callbacks[i], reason, &callback)) {
            *stage = callback;
            return TITLE_STOPPED;
        }
        ++row->tlsCallbacks;
    }
    if (reason == TITLE_PROCESS_ATTACH) {
        if (image->liftedEntryRVA) {
            if (!title_group_call(session, image, image->liftedEntryRVA, reason, stage)) return TITLE_STOPPED;
            if (!stage->status) {
                title_group_callable &= ~(1u << index);
                return TITLE_REJECTED;
            }
        }
        ++session->report->attached;
    } else {
        ++session->report->detached;
        title_group_callable &= ~(1u << index);
    }
    return TITLE_ACCEPTED;
}

static int title_group_tls(TitleTlsThread *thread, TitleThreadContext *guest,
                           MetalCityTitleGroupModule *rows, unsigned count) {
    TitleTlsTemplate templates[TITLE_TLS_LIMIT];
    unsigned indices[TITLE_TLS_LIMIT], used = 0;
    for (unsigned i = 0; i < count; ++i) {
        const TitleImage *image = startup_images[i];
        const TitleGroupPlan *plan = &startup_plans[i];
        if (!image->hasTLS || !plan->allowed) continue;
        u64 base = (u64)*image->unit->img;
        if (!plan->indexRVA || plan->indexRVA % 4 ||
            !title_access(base + plan->indexRVA, 4, 0x80000000u, 0x20000000u)) return 0;
        indices[used] = i;
        templates[used++] = (TitleTlsTemplate){
            (const u8 *)(base + plan->templateRVA), plan->templateBytes, plan->zeroBytes, plan->alignment
        };
    }
    if (!used) return 1;
    if (!title_tls_install(thread, guest->teb, templates, used)) return 0;
    for (unsigned slot = 0; slot < used; ++slot) {
        unsigned i = indices[slot];
        st32(*startup_images[i]->unit->img + startup_plans[i].indexRVA, slot);
        rows[i].tlsIndex = slot;
    }
    title_session_tls = thread;
    return 1;
}

static int32_t title_run_group(const char *identity, MetalCityTitleGroupReport *report,
                               MetalCityTitleGroupModule *rows, u32 capacity, u32 traceTarget,
                               MetalCityTitleProcessReport *processReport
#if TITLE_PROCESS_ENABLED
                               , MetalCityTitleWritableReport *writable
#endif
                               ) {
    const unsigned count = sizeof startup_images / sizeof *startup_images;
    if (count >= TITLE_MODULE_LIMIT || capacity != count || !rows || !report || !identity ||
        __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(rows, 0, count * sizeof *rows);
    memset(report, 0, sizeof *report);
    int status = 2;
    if (strcmp(identity, title_identity) || images_n() || n_imps || tl_gs || tl_lo || tl_hi || title_session_teb)
        goto done;
    u64 started = uptime(), cookie = 0;
    TitleThreadContext guest = {0};
    TitleTlsThread tls = {0};
    u8 *backing[TITLE_MODULE_LIMIT] = {0};
    TitleGroupSession session = {&guest, rows, report, {0}, NULL, TITLE_DIAGNOSTIC_STACK_BYTES};
#if TITLE_PROCESS_ENABLED
    TitleProcessState process = {0};
    const unsigned executable = count - 1;
    session.stackBytes = TITLE_MAIN_STACK_BYTES;
#endif
    title_group_images = startup_images;
    title_group_count = count;
    title_teb_initialize(guest.teb, title_process_id(), 1);
    title_session_teb = guest.teb;
    title_session_context = &guest;
    while (!cookie) arc4random_buf(&cookie, sizeof cookie);
    title_pointer_cookie_set(cookie);
    rt_thread_init(guest.teb, NULL, NULL);
    for (unsigned i = 0; i < count; ++i) {
        u64 base = 0;
        rows[i].tlsIndex = UINT32_MAX;
        if (!register_image(startup_images[i], i, &backing[i], &rows[i].inspection, &base)) {
            status = 3;
            goto cleanup;
        }
        ++report->registered;
        report->imageBytes += rows[i].inspection.imageBytes;
    }
#if TITLE_PROCESS_ENABLED
    if (!title_process_initialize(&process, &guest, groupmain_image.name, (u64)*groupmain_image.unit->img)) {
        status = 6;
        goto cleanup;
    }
    if (processReport) processReport->processContextReady = 1;
    int hooks = title_process_xmem_table(&groupmain_image, &images[executable]);
    if (hooks < 0) {
        status = 9;
        goto cleanup;
    }
    if (hooks && processReport) processReport->reserved |= METALCITY_TITLE_PROBE_XMEM_TABLE;
#endif
    unsigned tokens = 0;
    for (unsigned i = 0; i < count; ++i) {
        MetalCityTitleInspection *inspection = &rows[i].inspection;
        if (!inspect_imports(startup_images[i], inspection) ||
            !bind_imports(startup_images[i], NULL, inspection, &rows[i].crossBindings) ||
            !verify_bound_slots(startup_images[i], NULL, inspection, &tokens)) {
            ++inspection->invalidBindings;
            status = 4;
            goto cleanup;
        }
        inspection->unresolved = inspection->imports - inspection->bound;
        report->bound += inspection->bound;
    }
    if (tokens != n_imps) goto cleanup;
    int tls_ok = title_group_tls(&tls, &guest, rows, count);
    report->tlsBlocks = tls.count;
    unsigned selected = 0;
    u32 ready = 0;
    u32 traced = 0;
#if defined(_WIN32) && TITLE_PROCESS_ENABLED
    if (traceTarget < executable) {
        traced = 1u << traceTarget;
        for (unsigned i = traceTarget + 1; i-- > 0;)
            if (traced & (1u << i)) traced |= startup_plans[i].dependencies;
    }
#else
    (void)traceTarget;
#endif
    for (unsigned i = 0; i < count; ++i) {
        const TitleGroupPlan *plan = &startup_plans[i];
        MetalCityTitleGroupModule *row = &rows[i];
        if (traced && !(traced & (1u << i))) row->blocker = TITLE_GROUP_DEPENDENCY;
        else if (!traced && row->inspection.unresolved) row->blocker = TITLE_GROUP_IMPORTS;
        else if (!plan->allowed) row->blocker = TITLE_GROUP_METADATA;
        else if (startup_images[i]->hasTLS && !tls_ok) row->blocker = TITLE_GROUP_TLS;
#if TITLE_PROCESS_ENABLED
        else if (i == executable) row->blocker = !TITLE_MAIN_COMPLETE ? TITLE_GROUP_EXECUTABLE_SLICE :
            ready != (1u << executable) - 1 ? TITLE_GROUP_DEPENDENCY : 0;
#endif
        else if (plan->dependencies & ~ready) row->blocker = TITLE_GROUP_DEPENDENCY;
        else {
            if (row->inspection.unresolved) row->blocker = TITLE_GROUP_IMPORTS;
            ready |= 1u << i;
            session.order[selected++] = i;
        }
    }
#if TITLE_PROCESS_ENABLED
    if (processReport) processReport->entryBlocker = rows[executable].blocker;
#endif
    if (selected || processReport) {
        session.stack = malloc(session.stackBytes);
        if (!session.stack) {
            status = 5;
            goto cleanup;
        }
#if TITLE_PROCESS_ENABLED
        title_group_storage_probe(&session);
        if (!title_files->report->storageProbePassed) {
            status = 7;
            goto cleanup;
        }
        title_group_scratch_probe(&session, writable);
        if (!writable->scratchProbePassed) {
            status = 8;
            goto cleanup;
        }
        const u32 interop = METALCITY_TITLE_PROBE_FORMAT | METALCITY_TITLE_PROBE_ROOT_BLOB |
                            METALCITY_TITLE_PROBE_XMEM_QUERY;
        processReport->reserved |= title_group_interop_probe(&session);
        if ((processReport->reserved & interop) != interop) {
            status = 10;
            goto cleanup;
        }
#endif
        enum TitleAttachState states[TITLE_MODULE_LIMIT] = {0};
        int transitioning = 0;
#if defined(_WIN32) && TITLE_PROCESS_ENABLED
        title_trace_import_access = traced != 0;
#endif
        int attached = !selected || title_attach_sequence(states, selected, &transitioning, title_group_transition, &session);
        int canDetach = attached;
#if TITLE_PROCESS_ENABLED
        if (processReport && attached && !rows[executable].blocker && TITLE_MAIN_COMPLETE) {
            const TitleGroupPlan *plan = &startup_plans[executable];
            MetalCityTitleGroupModule *main = &rows[executable];
            title_group_callable |= 1u << executable;
            for (unsigned i = 0; canDetach && i < plan->callbackCount; ++i) {
                canDetach = title_group_call(&session, &groupmain_image, plan->callbacks[i],
                                             TITLE_PROCESS_ATTACH, &main->attach);
                if (canDetach) ++main->tlsCallbacks;
            }
            if (canDetach) {
                processReport->entryAttempted = 1;
                canDetach = title_group_invoke(&session, &groupmain_image, groupmain_image.liftedEntryRVA,
                                               0, 1, &main->attach);
            }
            for (unsigned i = 0; canDetach && i < plan->callbackCount; ++i) {
                canDetach = title_group_call(&session, &groupmain_image, plan->callbacks[i],
                                             TITLE_PROCESS_DETACH, &main->detach);
                if (canDetach) ++main->tlsCallbacks;
            }
            title_group_callable &= ~(1u << executable);
        } else if (processReport && !attached && !processReport->entryBlocker) {
            processReport->entryBlocker = TITLE_GROUP_DEPENDENCY;
        }
#endif
        if (selected && canDetach)
            title_detach_sequence(states, selected, &transitioning, title_group_transition, &session);
#if defined(_WIN32) && TITLE_PROCESS_ENABLED
        title_trace_import_access = 0;
#endif
    }
    status = 0;
cleanup:
    title_group_callable = 0;
    title_files_finish();
    title_session_tls = NULL;
    title_tls_release(&tls, guest.teb);
    title_process_clear(&guest);
    clear_registry();
    free(session.stack);
    for (unsigned i = 0; i < count; ++i) free(backing[i]);
    rt_thread_init(NULL, NULL, NULL);
    title_session_teb = NULL;
    title_session_context = NULL;
    title_group_images = NULL;
    title_group_count = 0;
    report->liveAllocations = images_n() + n_imps;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) report->liveAllocations += title_heap[i].pointer != NULL;
    report->liveSlots = title_guest_slots();
    report->elapsedNs = uptime() - started;
done:
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}

#if TITLE_PROCESS_ENABLED
static int32_t title_attempt_process(const char *identity, MetalCityTitleWritableReport *report,
                                          MetalCityTitleGroupModule *rows, u32 capacity,
                                          const uint8_t *input, size_t length,
                                          const MetalCityTitleFileHost *host,
                                          const MetalCityTitleScratchHost *scratch, u32 traceTarget) {
    if (!report || !input || length != TITLE_MAIN_FILE_BYTES || title_process_input || title_files ||
        !host || !host->open || !host->read || !host->close ||
        !scratch || !scratch->open || !scratch->read || !scratch->write || !scratch->sync || !scratch->close) return 1;
    memset(report, 0, sizeof *report);
    TitleFileSession files = {.host = host, .scratch = scratch, .report = &report->storage, .nextHandle = 0x4d430000};
    title_files = &files;
    title_process_input = input;
    title_process_input_size = length;
    int32_t result = title_run_group(identity, &report->storage.process.group, rows, capacity, traceTarget,
                                     &report->storage.process, report);
    title_files = NULL;
    title_process_input = NULL;
    title_process_input_size = 0;
    return result;
}

int32_t metalcity_attempt_title_process_v3(const char *identity, MetalCityTitleWritableReport *report,
                                          MetalCityTitleGroupModule *rows, u32 capacity,
                                          const uint8_t *input, size_t length, const MetalCityTitleFileHost *host,
                                          const MetalCityTitleScratchHost *scratch) {
    return title_attempt_process(identity, report, rows, capacity, input, length, host, scratch, UINT32_MAX);
}

#ifdef _WIN32
int32_t metalcity_trace_title_attach_v1(const char *identity, MetalCityTitleWritableReport *report,
                                         MetalCityTitleGroupModule *rows, u32 capacity,
                                         const uint8_t *input, size_t length, const MetalCityTitleFileHost *host,
                                         const MetalCityTitleScratchHost *scratch, u32 target) {
    if (capacity < 2 || target >= capacity - 1) return 1;
    return title_attempt_process(identity, report, rows, capacity, input, length, host, scratch, target);
}
#endif
#else
int32_t metalcity_attempt_title_group_v1(const char *identity, MetalCityTitleGroupReport *report,
                                        MetalCityTitleGroupModule *rows, u32 capacity) {
    return title_run_group(identity, report, rows, capacity, UINT32_MAX, NULL);
}
#endif
