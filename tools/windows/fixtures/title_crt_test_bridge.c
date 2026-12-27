/* Windows differential harness for a project-owned lifted guest. */
#include "rt.h"
#include "aot_host_memory.h"
#include "title_crt_image.h"

static void *title_host_allocate(u32 bytes) { return malloc(bytes); }
static void title_host_release(void *pointer) { free(pointer); }
static int title_guest_range(u64 ptr, u32 width, u32 required, u32 forbidden) {
    (void)ptr; (void)width; (void)required; (void)forbidden;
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
void rt_trap(const char *reason) { (void)reason; __builtin_trap(); }
#include "title_system_imports.h"

static TitleThreadContext *title_active_crt_context(const Cpu *cpu) {
    return (TitleThreadContext *)title_active_teb(cpu);
}

static _Alignas(16) u8 image[TITLE_CRT_IMAGE_BYTES];
static u8 tokens[TITLE_IMPORT_LIMIT];

void rt_dispatch(Cpu *cpu, u64 address) {
    u64 index = address - (u64)tokens;
    if (index >= TITLE_IMPORT_LIMIT || !title_import_adapters[index].handler) rt_trap("invalid fixture token");
    cpu->r[4] += 8;
    title_import_adapters[index].handler(cpu);
}

__declspec(dllexport) u32 title_crt_lifted(void) {
    _Alignas(16) u8 stack[512] = {0};
    TitleThreadContext guest = {0};
    u8 *teb = guest.teb;
    Cpu cpu = {0};
    title_teb_initialize(teb, 1, 2);
    test_teb = teb;
    cpu.gs_base = (u64)teb;
    cpu.r[4] = (u64)(stack + sizeof stack - 0x48);
    IMG = image;
    st64(image + TITLE_MALLOC_IAT, (u64)&tokens[TITLE_IMPORT_MALLOC]);
    st64(image + TITLE_CALLOC_IAT, (u64)&tokens[TITLE_IMPORT_CALLOC]);
    st64(image + TITLE_FREE_IAT, (u64)&tokens[TITLE_IMPORT_FREE]);
    st64(image + TITLE_STRNCMP_IAT, (u64)&tokens[TITLE_IMPORT_STRNCMP]);
    st64(image + TITLE_GETCURRENTTHREADID_IAT, (u64)&tokens[TITLE_IMPORT_THREAD_ID]);
    st64(image + TITLE_GETLASTERROR_IAT, (u64)&tokens[TITLE_IMPORT_GET_LAST_ERROR]);
    st64(image + TITLE_SETLASTERROR_IAT, (u64)&tokens[TITLE_IMPORT_SET_LAST_ERROR]);
    st64(image + TITLE_GETCURRENTPROCESS_IAT, (u64)&tokens[TITLE_IMPORT_CURRENT_PROCESS]);
    st64(image + TITLE_RTLPCTOFILEHEADER_IAT, (u64)&tokens[TITLE_IMPORT_PC_TO_FILE_HEADER]);
    st64(image + TITLE_INITIALIZESLISTHEAD_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_INIT]);
    st64(image + TITLE_INTERLOCKEDPUSHENTRYSLIST_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_PUSH]);
    st64(image + TITLE_INTERLOCKEDFLUSHSLIST_IAT, (u64)&tokens[TITLE_IMPORT_SLIST_FLUSH]);
    st64(image + TITLE_STRCPY_S_IAT, (u64)&tokens[TITLE_IMPORT_STRCPY_S]);
    st64(image + TITLE__INITIALIZE_ONEXIT_TABLE_IAT, (u64)&tokens[TITLE_IMPORT_ONEXIT_INIT]);
    u32 result = 0;
    for (unsigned i = 0; i < rt_table_n; ++i) {
        if (rt_table[i].rva != TITLE_CRT_ENTRY || rt_table[i].pad) continue;
        rt_table[i].fn(&cpu);
        if (!title_heap_bytes && cpu.r[4] == (u64)(stack + sizeof stack - 0x40)) result = (u32)cpu.r[0];
        break;
    }
    title_heap_clear();
    test_teb = NULL;
    IMG = NULL;
    return result;
}
