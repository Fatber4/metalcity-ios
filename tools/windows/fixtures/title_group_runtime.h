#include "title_attach_sequence.h"

/* Every stage uses the same pinned runtime registry and guest call boundary.
 * The manifest lists groups in dependency order. A failed supervisor scope
 * prevents further guest callbacks and leaves cleanup to the host. */
enum {
    TITLE_GROUP_IMPORTS = 1, TITLE_GROUP_DEPENDENCY = 2,
    TITLE_GROUP_METADATA = 3, TITLE_GROUP_TLS = 4,
};

typedef struct {
    TitleThreadContext *guest;
    MetalCityTitleGroupModule *rows;
    MetalCityTitleGroupReport *report;
    unsigned order[TITLE_MODULE_LIMIT];
    u8 *stack;
} TitleGroupSession;

static int title_group_call(TitleGroupSession *session, const TitleImage *image, u32 rva,
                            unsigned reason, MetalCityTitleAttachStage *stage) {
    memset(session->stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
    rt_thread_init(session->guest->teb, session->stack, session->stack + TITLE_DIAGNOSTIC_STACK_BYTES);
    st64(session->guest->teb + 0x08, (u64)tl_hi);
    st64(session->guest->teb + 0x10, (u64)tl_lo);
    u64 base = (u64)*image->unit->img;
    TitleMemoryProbe call = {base + rva, {base, reason, 0}, 3};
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

int32_t metalcity_attempt_title_group_v1(const char *identity, MetalCityTitleGroupReport *report,
                                        MetalCityTitleGroupModule *rows, u32 capacity) {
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
    TitleGroupSession session = {&guest, rows, report, {0}, NULL};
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
    for (unsigned i = 0; i < count; ++i) {
        const TitleGroupPlan *plan = &startup_plans[i];
        MetalCityTitleGroupModule *row = &rows[i];
        if (row->inspection.unresolved) row->blocker = TITLE_GROUP_IMPORTS;
        else if (!plan->allowed) row->blocker = TITLE_GROUP_METADATA;
        else if (startup_images[i]->hasTLS && !tls_ok) row->blocker = TITLE_GROUP_TLS;
        else if (plan->dependencies & ~ready) row->blocker = TITLE_GROUP_DEPENDENCY;
        else {
            ready |= 1u << i;
            session.order[selected++] = i;
        }
    }
    if (selected) {
        session.stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
        if (!session.stack) {
            status = 5;
            goto cleanup;
        }
        enum TitleAttachState states[TITLE_MODULE_LIMIT] = {0};
        int transitioning = 0;
        if (title_attach_sequence(states, selected, &transitioning, title_group_transition, &session))
            title_detach_sequence(states, selected, &transitioning, title_group_transition, &session);
    }
    status = 0;
cleanup:
    title_group_callable = 0;
    title_session_tls = NULL;
    title_tls_release(&tls, guest.teb);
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
