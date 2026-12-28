#if TITLE_HAS_DEPENDENCY && TITLE_ATTACH_ELIGIBLE
#include "title_attach_sequence.h"

typedef struct {
    TitleThreadContext *guest;
    MetalCityTitleAttachReport *report;
    u8 *stack;
} TitleRealSession;

/* Compare the same registered PE header read with and without the guard.
 * The reference reads a fixed address from the host-owned image. */
enum { TITLE_BENCHMARK_READS = 8192 };

typedef struct {
    volatile const u8 *address;
    int checked;
} TitleMemoryBenchmark;

static u32 title_benchmark_read(void *context) {
    TitleMemoryBenchmark *probe = context;
    u32 checksum = 0;
    for (unsigned i = 0; i < TITLE_BENCHMARK_READS; ++i) {
        if (probe->checked)
            title_validate_lifted_memory((u64)probe->address, 1, TITLE_MEMORY_READ, 1, 0, 0);
        checksum += *probe->address;
    }
    return checksum;
}

static void title_benchmark_memory(MetalCityTitleAttachReport *report) {
    TitleMemoryBenchmark probe = {*primary_image.unit->img, 0};
    MetalCityBoundaryCase result;
    u32 reference;
    u64 start = uptime();
    if (!title_boundary_run(title_benchmark_read, &probe, 1, &result) ||
        result.outcome != METALCITY_BOUNDARY_RETURNED) return;
    report->benchmarkRawNs = uptime() - start;
    reference = result.status;
    probe.checked = 1;
    start = uptime();
    if (!title_boundary_run(title_benchmark_read, &probe, 1, &result) ||
        result.outcome != METALCITY_BOUNDARY_RETURNED || result.status != reference) return;
    report->benchmarkCheckedNs = uptime() - start;
    report->benchmarkReads = TITLE_BENCHMARK_READS;
}

static enum TitleAttachResult title_real_attach_call(void *context, unsigned module,
                                                     enum TitleAttachReason reason) {
    TitleRealSession *session = context;
    const TitleImage *image = module ? &primary_image : &dependency_image;
    MetalCityTitleAttachStage *stage;
    if (reason == TITLE_PROCESS_ATTACH)
        stage = module ? &session->report->primaryAttach : &session->report->dependencyAttach;
    else
        stage = module ? &session->report->primaryDetach : &session->report->dependencyDetach;
    enum { checkpointLimit = 4096 };
    memset(session->stack, 0, TITLE_DIAGNOSTIC_STACK_BYTES);
    rt_thread_init(session->guest->teb, session->stack, session->stack + TITLE_DIAGNOSTIC_STACK_BYTES);
    u64 base = (u64)*image->unit->img;
    /* Explicit diagnostic load, so lpReserved is NULL. */
    TitleMemoryProbe call = {base + image->liftedEntryRVA, {base, reason, 0}, 3};
    title_memory = (TitleMemoryReport){0};
    MetalCityBoundaryCase result = {0};
    u64 started = uptime();
    int ran = title_boundary_run(title_memory_probe_call, &call, checkpointLimit, &result);
    *stage = (MetalCityTitleAttachStage){
        uptime() - started, title_memory.checks, title_memory.address, title_memory.width,
        image->liftedEntryRVA, result.outcome, result.status, result.checks, result.imports,
        title_memory.access, title_memory.unit, title_memory.line
    };
    title_reset_lifted_thread();
    rt_thread_init(session->guest->teb, NULL, NULL);
    if (!ran || result.outcome != METALCITY_BOUNDARY_RETURNED || !result.checks)
        return TITLE_STOPPED;
    return result.status || reason == TITLE_PROCESS_DETACH ? TITLE_ACCEPTED : TITLE_REJECTED;
}

static void title_run_real_attach(TitleThreadContext *guest, MetalCityTitleAttachReport *report) {
    if (!primary_image.liftedEntryRVA || !dependency_image.liftedEntryRVA ||
        primary_image.hasTLS || dependency_image.hasTLS || title_guest_slots() || title_heap_bytes) return;
    u8 *stack = malloc(TITLE_DIAGNOSTIC_STACK_BYTES);
    if (!stack) return;
    TitleRealSession session = {guest, report, stack};
    TitleAttachPair pair = {{TITLE_BOUND, TITLE_BOUND}, 0};
    title_benchmark_memory(report);
    report->eligibility = 1;
    report->attached = title_attach_pair(&pair, title_real_attach_call, &session);
    if (report->attached)
        report->detached = title_detach_pair(&pair, title_real_attach_call, &session);
    free(stack);
}
#endif
