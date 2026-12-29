/* Windows differential harness for a project-owned lifted guest. */
#include "rt.h"
#include "aot_host_memory.h"
#include "title_crt_image.h"

static void *title_host_allocate(u32 bytes) { return malloc(bytes); }
static void title_host_release(void *pointer) { free(pointer); }
static u64 stack_base, stack_size;
static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden) {
    if (stack_base && ptr >= stack_base && ptr - stack_base < stack_size &&
        width <= stack_size - (ptr - stack_base))
        return !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u);
    if (IMG && ptr >= (u64)IMG && ptr - (u64)IMG < TITLE_CRT_IMAGE_BYTES &&
        width <= TITLE_CRT_IMAGE_BYTES - (ptr - (u64)IMG))
        return required == 0x20000000u && forbidden == 0x80000000u;
    return 0;
}
static u64 title_monotonic_ns(void) { return 0; }
static u64 title_realtime_ns(void) { return 0; }
static u32 title_process_id(void) { return 0; }
static u8 *test_teb;
static u8 *title_active_teb(const Cpu *cpu) {
    return cpu->gs_base == (u64)test_teb ? test_teb : NULL;
}
static u64 title_registered_pc_base(u64 pc) {
    return IMG && pc - (u64)IMG < TITLE_CRT_IMAGE_BYTES ? (u64)IMG : 0;
}
__declspec(dllimport) __declspec(noreturn) void __stdcall ExitProcess(unsigned code);
void rt_trap(const char *reason) {
    /* This fixture runs only in a child process. Give an invalid-token
     * rejection a distinct status from other traps and native faults. */
    const char expected[] = "invalid fixture token";
    unsigned index = 0;
    while (expected[index] && expected[index] == reason[index]) ++index;
    ExitProcess(expected[index] == reason[index] ? 93u : 94u);
}

/* The lifted comparison fixture only dispatches import tokens. The separate
 * system-import harness exercises registered new-handler callbacks. */
static int title_callback_available(const Cpu *cpu, u64 address) {
    (void)cpu;
    (void)address;
    return 0;
}

static u32 title_call_new_handler(u64 address, u64 bytes) {
    (void)address;
    (void)bytes;
    rt_trap("callback outside fixture dispatch");
    return 0;
}

#include "title_system_imports.h"
#include "title_attach_sequence.h"

static TitleThreadContext *title_active_crt_context(const Cpu *cpu) {
    return (TitleThreadContext *)title_active_teb(cpu);
}

static _Alignas(16) u8 image[TITLE_CRT_IMAGE_BYTES];
static u8 tokens[TITLE_IMPORT_LIMIT];

void rt_dispatch(Cpu *cpu, u64 address) {
    u64 index = address - (u64)tokens;
    if (index >= TITLE_IMPORT_LIMIT || !title_import_adapters[index].handler) rt_trap("invalid fixture token");
    title_import_adapters[index].handler(cpu);
    cpu->r[4] += 8;
}

static u32 run_lifted(u32 reason, u64 reserved, int invalidTarget) {
    _Alignas(16) u8 stack[2048] = {0};
    TitleThreadContext guest = {0};
    u8 *teb = guest.teb;
    Cpu cpu = {0};
    title_teb_initialize(teb, 1, 2);
    title_pointer_cookie_set(0x753801baaa636d60ull);
    test_teb = teb;
    stack_base = (u64)stack;
    stack_size = sizeof stack;
    cpu.gs_base = (u64)teb;
    cpu.r[4] = (u64)(stack + sizeof stack - 0x48);
    IMG = image;
    cpu.r[1] = (u64)image;
    cpu.r[2] = reason;
    cpu.r[8] = reserved;
    st64(image + TITLE_MALLOC_IAT, (u64)&tokens[TITLE_IMPORT_MALLOC]);
    st64(image + TITLE_CALLOC_IAT, (u64)&tokens[TITLE_IMPORT_CALLOC]);
    st64(image + TITLE_FREE_IAT, (u64)&tokens[TITLE_IMPORT_FREE]);
    st64(image + TITLE_STRNCMP_IAT, (u64)&tokens[TITLE_IMPORT_STRNCMP]);
    st64(image + TITLE_GETCURRENTTHREADID_IAT, (u64)&tokens[TITLE_IMPORT_THREAD_ID]);
    st64(image + TITLE_GETLASTERROR_IAT, (u64)&tokens[TITLE_IMPORT_GET_LAST_ERROR]);
    st64(image + TITLE_SETLASTERROR_IAT, (u64)&tokens[TITLE_IMPORT_SET_LAST_ERROR]);
    st64(image + TITLE_GETCURRENTPROCESS_IAT, (u64)&tokens[TITLE_IMPORT_CURRENT_PROCESS]);
    st64(image + TITLE_RTLPCTOFILEHEADER_IAT, (u64)&tokens[TITLE_IMPORT_PC_TO_FILE_HEADER]);
    st64(image + TITLE_RTLCAPTURECONTEXT_IAT,
         invalidTarget ? 1 : (u64)&tokens[TITLE_IMPORT_CAPTURE_CONTEXT]);
    st64(image + TITLE_INITIALIZESLISTHEAD_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_INIT]);
    st64(image + TITLE_INTERLOCKEDPUSHENTRYSLIST_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_PUSH]);
    st64(image + TITLE_INTERLOCKEDFLUSHSLIST_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_FLUSH]);
    st64(image + TITLE_STRCPY_S_IAT, (u64)&tokens[TITLE_IMPORT_STRCPY_S]);
    st64(image + TITLE__INITIALIZE_ONEXIT_TABLE_IAT, (u64)&tokens[TITLE_IMPORT_ONEXIT_INIT]);
    st64(image + TITLE_ENCODEPOINTER_IAT, (u64)&tokens[TITLE_IMPORT_ENCODE_POINTER]);
    st64(image + TITLE_DECODEPOINTER_IAT, (u64)&tokens[TITLE_IMPORT_DECODE_POINTER]);
    u32 result = 0;
    for (unsigned i = 0; i < rt_table_n; ++i) {
        if (rt_table[i].rva != TITLE_CRT_ENTRY || rt_table[i].pad) continue;
        rt_table[i].fn(&cpu);
        if (!title_heap_bytes && cpu.r[4] == (u64)(stack + sizeof stack - 0x40)) result = (u32)cpu.r[0];
        break;
    }
    title_heap_clear();
    title_pointer_cookie_set(0);
    test_teb = NULL;
    stack_base = stack_size = 0;
    IMG = NULL;
    return result;
}

__declspec(dllexport) u32 title_crt_lifted(void) {
    return run_lifted(TITLE_PROCESS_ATTACH, 0, 0);
}

__declspec(dllexport) u32 title_execution_boundary_test(u32 mode) {
    return run_lifted(mode == 1 ? 2 : TITLE_PROCESS_ATTACH, 0, mode == 2);
}

typedef struct {
    TitleAttachPair pair;
    unsigned trace, calls, rejectedReentries;
    int failModule;
    unsigned stopAtCall;
} TitleAttachFixture;

static enum TitleAttachResult call_initializer(void *raw, unsigned module, enum TitleAttachReason reason) {
    TitleAttachFixture *test = raw;
    if (!title_attach_pair(&test->pair, call_initializer, test) &&
        !title_detach_pair(&test->pair, call_initializer, test)) ++test->rejectedReentries;
    test->trace = test->trace * 10 + 1 + module + 2 * reason;
    ++test->calls;
    if (test->calls == test->stopAtCall) return TITLE_STOPPED;
    return run_lifted(reason, reason == TITLE_PROCESS_ATTACH && (int)module == test->failModule, 0)
        ? TITLE_ACCEPTED : TITLE_REJECTED;
}

typedef struct {
    unsigned trace;
    int busy, stop;
} TitleMultiAttachFixture;

static enum TitleAttachResult call_multimodule_initializer(void *raw, unsigned module,
                                                            enum TitleAttachReason reason) {
    TitleMultiAttachFixture *test = raw;
    if (!test->busy) return TITLE_STOPPED;
    if (module == 1) return TITLE_ACCEPTED; /* An image without a PE entry. */
    test->trace = test->trace * 10 + module + 1 + 4 * reason;
    if (module == 3 && reason == TITLE_PROCESS_ATTACH) return TITLE_REJECTED;
    if (test->stop && reason == TITLE_PROCESS_DETACH) return TITLE_STOPPED;
    return TITLE_ACCEPTED;
}

__declspec(dllexport) unsigned title_attach_sequence_test(void) {
    TitleAttachFixture test = {.failModule = -1};
    if (!title_attach_pair(&test.pair, call_initializer, &test) ||
        title_attach_pair(&test.pair, call_initializer, &test) ||
        !title_detach_pair(&test.pair, call_initializer, &test) ||
        title_detach_pair(&test.pair, call_initializer, &test) ||
        test.trace != 3421 || test.rejectedReentries != test.calls ||
        test.pair.state[0] != TITLE_UNLOADED || test.pair.state[1] != TITLE_UNLOADED) return 1;
    test = (TitleAttachFixture){.failModule = 1};
    if (title_attach_pair(&test.pair, call_initializer, &test) ||
        test.trace != 341 || test.rejectedReentries != test.calls ||
        test.pair.state[0] != TITLE_UNLOADED || test.pair.state[1] != TITLE_FAILED) return 2;
    test = (TitleAttachFixture){.failModule = 0};
    if (title_attach_pair(&test.pair, call_initializer, &test) ||
        test.trace != 3 || test.rejectedReentries != test.calls ||
        test.pair.state[0] != TITLE_FAILED || test.pair.state[1] != TITLE_BOUND) return 3;
    if (test.pair.busy) return 4;
    test = (TitleAttachFixture){.failModule = -1, .stopAtCall = 2};
    if (title_attach_pair(&test.pair, call_initializer, &test) ||
        test.trace != 34 || test.pair.busy ||
        test.pair.state[0] != TITLE_UNLOADED || test.pair.state[1] != TITLE_FAILED) return 5;
    test = (TitleAttachFixture){.failModule = -1, .stopAtCall = 3};
    if (!title_attach_pair(&test.pair, call_initializer, &test) ||
        title_detach_pair(&test.pair, call_initializer, &test) ||
        test.trace != 342 || test.pair.busy ||
        test.pair.state[0] != TITLE_UNLOADED || test.pair.state[1] != TITLE_UNLOADED) return 6;
    for (int stop = 0; stop < 2; ++stop) {
        TitleMultiAttachFixture multi = {.stop = stop};
        enum TitleAttachState states[] = {TITLE_BOUND, TITLE_BOUND, TITLE_BOUND, TITLE_BOUND};
        if (title_attach_sequence(states, 4, &multi.busy, call_multimodule_initializer, &multi) ||
            multi.busy || multi.trace != (stop ? 5783 : 57831) ||
            states[0] != TITLE_UNLOADED || states[1] != TITLE_UNLOADED ||
            states[2] != TITLE_UNLOADED || states[3] != TITLE_FAILED) return 7;
    }
    return 0;
}
