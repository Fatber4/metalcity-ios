/* Host-side checks of the exact raw callbacks compiled into the iOS probe. */
#include <stddef.h>
#include <stdint.h>
#include "rt.h"
#include "aot_host_memory.h"

static _Alignas(16) u8 title_image[96];
static u8 *test_image;
static const RtUnit rt_unit = {.img = &test_image};
static u64 test_counter, test_realtime;
static u32 test_pid;
static int test_sync_clock;
__declspec(dllimport) u64 __stdcall GetTickCount64(void);
__declspec(dllimport) void __stdcall Sleep(unsigned long);

static u64 title_monotonic_ns(void) { return test_sync_clock ? GetTickCount64() * 1000000u : test_counter; }
static u64 title_realtime_ns(void) { return test_realtime; }
static u32 title_process_id(void) { return test_pid; }
static u8 *test_teb;
static _Alignas(16) u8 critical_tebs[2][0x70];
static _Alignas(16) u8 critical_memory[40];
static _Alignas(16) u8 exception_storage[0x580];
static volatile u32 critical_counter;
static u8 *title_active_teb(const Cpu *cpu) {
    if (cpu->gs_base == (u64)critical_tebs[0]) return critical_tebs[0];
    if (cpu->gs_base == (u64)critical_tebs[1]) return critical_tebs[1];
    return cpu->gs_base == (u64)test_teb ? test_teb : NULL;
}
static u64 title_registered_pc_base(u64 pc) {
    return test_image && pc - (u64)test_image < sizeof title_image ? (u64)test_image : 0;
}
static _Alignas(16) u8 heap_block[64];
static unsigned heap_in_use, heap_releases;
static _Alignas(16) u8 heap_secondary[64];
static unsigned heap_secondary_enabled, heap_secondary_in_use;
static void *title_host_allocate(u32 bytes) {
    if (bytes > sizeof heap_block) return NULL;
    if (heap_in_use) {
        if (!heap_secondary_enabled || heap_secondary_in_use) return NULL;
        heap_secondary_in_use = 1;
        return heap_secondary;
    }
    heap_in_use = 1;
    memset(heap_block, 0xab, sizeof heap_block);
    return heap_block;
}
static void title_host_release(void *pointer) {
    if (pointer == heap_secondary && heap_secondary_in_use) {
        heap_secondary_in_use = 0;
        return;
    }
    if (pointer != heap_block || !heap_in_use) __builtin_trap();
    heap_in_use = 0;
    ++heap_releases;
}
void rt_trap(const char *reason) { (void)reason; __builtin_trap(); }

static int title_root_access(u64, u32, u32, u32);
static int title_guest_range(u64 address, u32 width, u32 required, u32 forbidden) {
    if (title_root_access(address, width, required, forbidden)) return 1;
    u64 exception_base = (u64)exception_storage;
    if (address >= exception_base && address - exception_base < sizeof exception_storage &&
        width <= sizeof exception_storage - (address - exception_base))
        return !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u);
    if (address == (u64)critical_memory && width <= sizeof critical_memory)
        return !(required & ~0xc0000000u) && !(forbidden & 0xc0000000u);
    if (!*rt_unit.img || address < (u64)*rt_unit.img) return 0;
    u64 rva = address - (u64)*rt_unit.img;
    /* [0,32) is writable, [32,64) is executable, [64,96) is read-only. */
    if (rva >= sizeof title_image || width > 32 - rva % 32) return 0;
    u32 flags = rva < 32 ? 0xc0000000 : rva < 64 ? 0x60000000 : 0x40000000;
    return (flags & required) == required && !(flags & forbidden);
}

#define TITLE_MODULE_SERVICES
#include "title_system_imports.h"

static char test_debug_log[1025];
static void title_debug_emit(const char *text) { memcpy(test_debug_log, text, strlen(text) + 1); }
static void title_sync_pause(void) { Sleep(1); }

static u64 title_root_token(u32 kind) { return 0x10000 + 16 * kind; }
static int title_xmem_image_region(u64 address, TitleXMemInformation *info) {
    (void)address;
    (void)info;
    return 0;
}

static TitleThreadContext test_crt;
static _Thread_local TitleThreadContext *test_worker_crt;

static TitleThreadContext *title_active_crt_context(const Cpu *cpu) {
    if (test_worker_crt && cpu->gs_base == (u64)test_worker_crt->teb) return test_worker_crt;
    return cpu->gs_base == (u64)test_crt.teb ? &test_crt : NULL;
}

__declspec(dllexport) unsigned title_diagnostic_test(void) {
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    memcpy(exception_storage, "guest", 6);
    cpu.r[1] = (u64)exception_storage;
    title_debug_string_a_import(&cpu);
    if (strcmp(test_debug_log, "guest")) return 1;
    st16(exception_storage, 0x03a9);
    st16(exception_storage + 2, 0xd83d);
    st16(exception_storage + 4, 0xde00);
    st16(exception_storage + 6, 0);
    title_debug_string_w_import(&cpu);
    if (strcmp(test_debug_log, "\xce\xa9\xf0\x9f\x98\x80")) return 2;
    cpu.x[0].q[0] = 0xfff0000000000000ull;
    title_isnan_import(&cpu);
    if (cpu.r[0]) return 3;
    cpu.x[0].q[0] = 0x7ff0000000000001ull;
    title_isnan_import(&cpu);
    if (cpu.r[0] != 1) return 4;
    test_teb = NULL;
    return 0;
}

__declspec(dllexport) unsigned title_tokenize_test(void) {
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    u8 *text = exception_storage, *sep = text + 32, *context = text + 64;
    for (unsigned i = 0; i < sizeof ",one,,two"; ++i) st16(text + 2 * i, ",one,,two"[i]);
    st16(sep, ',');
    st16(sep + 2, 0);
    st64(context, 0);
    cpu.r[1] = (u64)text;
    cpu.r[2] = (u64)sep;
    cpu.r[8] = (u64)context;
    title_wcstok_s_import(&cpu);
    if (cpu.r[0] != (u64)text + 2 || ld16(text + 8) || ld64(context) != (u64)text + 10) return 1;
    cpu.r[1] = 0;
    title_wcstok_s_import(&cpu);
    if (cpu.r[0] != (u64)text + 12 || ld64(context) != (u64)text + 18) return 2;
    title_wcstok_s_import(&cpu);
    if (cpu.r[0]) return 3;
    memcpy(text, "a|b", 4);
    memcpy(sep, "|", 2);
    cpu.r[1] = (u64)text;
    title_strtok_s_import(&cpu);
    if (cpu.r[0] != (u64)text || text[1] || ld64(context) != (u64)text + 2) return 4;
    test_teb = NULL;
    return 0;
}

__declspec(dllexport) unsigned title_integer_conversion_test(const u8 *input, u32 bytes,
        unsigned kind, unsigned base, u64 expected, u32 offset, int error) {
    void (*handlers[])(Cpu *) = {title_strtol_import, title_strtoul_import, title_strtoll_import,
        title_strtoull_import, title_wcstoull_import, title_atoi_import, title_atoll_import, title_wtoi_import};
    u8 *end = exception_storage + sizeof exception_storage - 8;
    if (kind >= sizeof handlers / sizeof *handlers || bytes > (size_t)(end - exception_storage)) return 1;
    memcpy(exception_storage, input, bytes);
    st64(end, 0);
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    test_crt.crtErrno = 0;
    cpu.r[1] = (u64)exception_storage;
    cpu.r[2] = (u64)end;
    cpu.r[8] = base;
    handlers[kind](&cpu);
    test_teb = NULL;
    if (cpu.r[0] != expected) return 2;
    if (test_crt.crtErrno != error) return 3;
    return kind < 5 ? ld64(end) != (u64)exception_storage + offset : ld64(end) != 0;
}

static unsigned test_cv_ready;
static u64 event_wait_handle;

__declspec(dllexport) unsigned title_event_test(unsigned mode) {
    Cpu cpu = {.gs_base = (u64)critical_tebs[mode == 1]};
    if (mode == 0) {
        title_teb_initialize(critical_tebs[0], 1, 23);
        title_teb_initialize(critical_tebs[1], 1, 24);
        title_event_reset();
        test_sync_clock = 1;
        cpu.r[8] = 1;
        title_create_event_w_import(&cpu);
        u64 handle = cpu.r[0];
        if (!handle) return 1;
        cpu.r[1] = handle;
        title_wait_event_import(&cpu);
        if (cpu.r[0]) return 2;
        title_wait_event_import(&cpu);
        if (cpu.r[0] != 258) return 3;
        title_close_file_import(&cpu);
        if (cpu.r[0] != 1) return 4;
        title_set_event_import(&cpu);
        if (cpu.r[0] || ld32(critical_tebs[0] + TITLE_TEB_ERROR) != 6) return 5;

        cpu.r[1] = 0;
        cpu.r[2] = 1;
        title_create_event_w_import(&cpu);
        handle = cpu.r[0];
        if (!handle) return 6;
        cpu.r[1] = handle;
        cpu.r[2] = 0;
        title_wait_event_import(&cpu);
        if (cpu.r[0]) return 7;
        title_wait_event_import(&cpu);
        if (cpu.r[0]) return 8;
        title_reset_event_import(&cpu);
        if (cpu.r[0] != 1) return 9;
        title_wait_event_import(&cpu);
        if (cpu.r[0] != 258) return 10;
        event_wait_handle = handle;
        return 0;
    }

    cpu.r[1] = event_wait_handle;
    if (mode == 1) {
        cpu.r[2] = 200;
        title_wait_event_import(&cpu);
        return cpu.r[0] != 0;
    }
    if (mode == 2) {
        for (unsigned attempt = 0; attempt < 150; ++attempt) {
            title_event_acquire();
            TitleEvent *event = title_event_find(event_wait_handle);
            int waiting = event && event->waiters;
            title_event_release();
            if (waiting) {
                title_set_event_import(&cpu);
                return cpu.r[0] != 1;
            }
            Sleep(1);
        }
        return 11;
    }
    title_close_file_import(&cpu);
    if (cpu.r[0] != 1) return 12;
    title_wait_event_import(&cpu);
    int ok = cpu.r[0] == UINT32_MAX && ld32(critical_tebs[0] + TITLE_TEB_ERROR) == 6;
    for (unsigned i = 0; i < TITLE_EVENT_LIMIT; ++i) ok = ok && !title_events[i].handle;
    test_sync_clock = 0;
    return !ok;
}

__declspec(dllexport) u64 title_c_locale_test(unsigned mode, const u8 *input, u32 bytes,
        u8 *output, u32 capacity, unsigned count, int *error) {
    u8 *guest_out = exception_storage + 128;
    if (bytes > 128 || capacity > 64) return UINT64_MAX;
    if (input) memcpy(exception_storage, input, bytes);
    if (output) memset(guest_out, '@', capacity);
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_crt.crtErrno = 0;
    if (mode < 2) {
        cpu.r[1] = output ? (u64)guest_out : 0;
        cpu.r[2] = (u64)exception_storage;
        cpu.r[8] = count;
        if (mode == 0) title_wcstombs_import(&cpu);
        else title_mbstowcs_import(&cpu);
        if (output) memcpy(output, guest_out, capacity);
    } else {
        cpu.r[1] = count;
        if (mode == 2) title_btowc_import(&cpu);
        else if (mode == 3) title_wctob_import(&cpu);
        else {
            title_strerror_import(&cpu);
            if (output && cpu.r[0]) {
                u32 length = (u32)strlen((const char *)cpu.r[0]) + 1;
                if (length <= capacity) memcpy(output, (const void *)cpu.r[0], length);
            }
        }
    }
    *error = test_crt.crtErrno;
    return mode == 4 ? cpu.r[0] != 0 : cpu.r[0];
}

__declspec(dllexport) u64 title_math_test(unsigned mode, u64 first, u64 second, int *exponent, int *error) {
    void (*handlers[])(Cpu *) = {title_ceilf_import, title_log_import, title_logf_import, title_pow_import,
        title_powf_import, title_ldexp_import, title_frexp_import};
    if (mode >= sizeof handlers / sizeof *handlers) return UINT64_MAX;
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_crt.crtErrno = 0;
    cpu.x[0].q[0] = first;
    cpu.x[1].q[0] = second;
    cpu.r[2] = mode == 6 ? (u64)exception_storage : second;
    handlers[mode](&cpu);
    if (mode == 6) *exponent = (int32_t)ld32(exception_storage);
    *error = test_crt.crtErrno;
    return cpu.x[0].q[0];
}

__declspec(dllexport) unsigned title_sync_test(unsigned role, int critical) {
    u8 *lock = exception_storage, *condition = lock + 64;
    Cpu cpu = {0};
    if (role == 0) {
        test_sync_clock = 1;
        title_sync_reset();
        test_cv_ready = 0;
        title_teb_initialize(critical_tebs[0], 1, 21);
        title_teb_initialize(critical_tebs[1], 1, 22);
        cpu.gs_base = (u64)critical_tebs[0];
        cpu.r[1] = (u64)lock;
        if (critical) {
            title_critical_init_import(&cpu);
            if (!cpu.r[0]) return 3;
        } else {
            title_srw_init_import(&cpu);
        }
        cpu.r[1] = (u64)condition;
        title_cv_init_import(&cpu);
        return 0;
    }
    if (role == 3) {
        int leaked = critical ? ld32(lock + 12) != 0 : ld64(lock) != 0;
        if (critical) title_critical_reset();
        test_sync_clock = 0;
        title_sync_reset();
        return leaked;
    }
    cpu.gs_base = (u64)critical_tebs[role - 1];
    if (role == 2) {
        for (unsigned i = 0; !__atomic_load_n(&test_cv_ready, __ATOMIC_ACQUIRE); ++i) {
            if (i == 250) return 9;
            Sleep(1);
        }
    }
    cpu.r[1] = (u64)lock;
    if (critical) title_critical_enter_import(&cpu);
    else title_srw_acquire_import(&cpu);
    unsigned failed = 0;
    if (role == 1) {
        if (critical) {
            title_critical_try_import(&cpu);
            if (cpu.r[0] != 1 || ld32(lock + 12) != 2) failed = 3;
            if (cpu.r[0]) title_critical_leave_import(&cpu);
        }
        __atomic_store_n(&test_cv_ready, 1, __ATOMIC_RELEASE);
        cpu.r[1] = (u64)condition;
        cpu.r[2] = (u64)lock;
        cpu.r[8] = 200;
        if (critical) title_cv_sleep_cs_import(&cpu);
        else title_cv_sleep_srw_import(&cpu);
        if (cpu.r[0] != 1) failed = 1;
        cpu.r[8] = 0;
        if (critical) title_cv_sleep_cs_import(&cpu);
        else title_cv_sleep_srw_import(&cpu);
        if (cpu.r[0] || ld32(critical_tebs[0] + TITLE_TEB_ERROR) != 1460) failed = 2;
    } else {
        cpu.r[1] = (u64)condition;
        title_cv_wake_all_import(&cpu);
    }
    cpu.r[1] = (u64)lock;
    if (critical) title_critical_leave_import(&cpu);
    else title_srw_release_import(&cpu);
    return failed;
}

__declspec(dllexport) unsigned title_root_signature_test(u8 *native_copy, u32 capacity, u32 version) {
    u8 *desc = exception_storage, *parameter = desc + 64, *out = desc + 128, *error = out + 8;
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    title_root_reset();
    memset(desc, 0, 256);
    st32(desc, version);
    st32(desc + 8, 1);
    st64(desc + 16, (u64)parameter);
    st32(parameter, 1);
    st32(parameter + 8, 2);
    st32(parameter + 12, 3);
    st32(parameter + 16, 4);
    cpu.r[1] = (u64)desc;
    cpu.r[2] = (u64)out;
    cpu.r[8] = (u64)error;
    title_serialize_root_signature_import(&cpu);
    if (cpu.r[0] || !ld64(out) || ld64(error)) return 1;
    cpu.r[1] = ld64(out);
    u64 blob = cpu.r[1];
    if (!title_access(blob, 8, 0x40000000u, 0) || title_access(blob, 8, 0x80000000u, 0)) return 2;
    u64 vtable = ld64((const void *)blob);
    if (!title_access(vtable, 40, 0x40000000u, 0) ||
        ld64((const void *)(vtable + 24)) != title_root_token(TITLE_IMPORT_BLOB_POINTER)) return 3;
    title_blob_size_import(&cpu);
    u32 bytes = (u32)cpu.r[0];
    if (bytes != 48 || bytes > capacity) return 4;
    title_blob_pointer_import(&cpu);
    u64 data = cpu.r[0];
    if (!title_access(data, bytes, 0x40000000u, 0) || title_access(data, bytes, 0x80000000u, 0)) return 5;
    memcpy(native_copy, (const void *)data, bytes);
    u8 *iid = out + 16;
    const u8 blob_id[] = {8,0xfb,0xa5,0x8b,0x95,0x51,0xe2,0x40,0xac,0x58,0x0d,0x98,0x9c,0x3a,1,2};
    memcpy(iid, blob_id, sizeof blob_id);
    cpu.r[2] = (u64)iid;
    cpu.r[8] = (u64)out;
    title_blob_query_import(&cpu);
    if (cpu.r[0] || ld64(out) != blob) return 6;
    title_blob_release_import(&cpu);
    if (cpu.r[0] != 1) return 7;
    title_blob_release_import(&cpu);
    if (cpu.r[0] || title_access(data, bytes, 0x40000000u, 0)) return 8;
    st64(desc + 16, 1);
    cpu.r[1] = (u64)desc;
    cpu.r[2] = (u64)out;
    cpu.r[8] = (u64)error;
    title_serialize_root_signature_import(&cpu);
    if (cpu.r[0] != TITLE_HR_INVALID) return 9;
    if (ld64(out)) return 11;
    if (!ld64(error)) return 12;
    cpu.r[1] = ld64(error);
    title_blob_release_import(&cpu);
    if (cpu.r[0]) return 10;
    title_root_reset();
    test_teb = NULL;
    return 0;
}

static u32 synthetic_open(void *context, u32 index, const char *path, u64 *size) {
    unsigned *live = context;
    if (*live || index || strcmp(path, "fixture.bin")) return 2;
    *live = 1;
    *size = (1ull << 32) + 32;
    return 0;
}

static u32 synthetic_read(void *context, u32 index, u64 offset, u8 *data, u32 count, u32 *actual) {
    if (*(unsigned *)context != 1 || index || offset != (1ull << 32) + 30 || count != 2) return 995;
    data[0] = 0x41;
    data[1] = 0x42;
    *actual = 2;
    return 0;
}

static u32 synthetic_close(void *context, u32 index) {
    unsigned *live = context;
    if (!*live || index) return 6;
    *live = 0;
    return 0;
}

__declspec(dllexport) unsigned title_startup_storage_test(void) {
    unsigned live = 0, failure = 0;
    MetalCityTitleFileHost host = {&live, synthetic_open, synthetic_read, synthetic_close};
    MetalCityTitleStorageReport report = {0};
    TitleFileSession session = {.host = &host, .report = &report, .nextHandle = 0x10000};
    title_files = &session;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    memset(exception_storage, 0, sizeof exception_storage);
    u8 *stack = exception_storage + 256;
    cpu.r[4] = (u64)stack;
    st64(test_teb + 8, (u64)stack + 128);
    st64(test_teb + 16, (u64)stack);
    st64(stack + 40, 3);
    cpu.r[1] = (u64)exception_storage;
    cpu.r[2] = 0x80000000u;
    memcpy(exception_storage, "G:\\..\\fixture.bin", sizeof "G:\\..\\fixture.bin");
    title_create_file_a_import(&cpu);
    if (cpu.r[0] != UINT64_MAX || report.filesOpened || report.fileError != 123) failure = 1;
    const char name[] = "G:\\fixture.bin";
    for (unsigned i = 0; i < sizeof name; ++i) st16(exception_storage + 2 * i, name[i]);
    title_create_file_w_import(&cpu);
    u64 handle = cpu.r[0];
    if (handle == UINT64_MAX || !live || report.filesOpened != 1) failure = 2;
    cpu.r[1] = handle;
    cpu.r[2] = (u64)exception_storage + 64;
    title_file_size_ex_import(&cpu);
    if (!cpu.r[0] || ld64(exception_storage + 64) != (1ull << 32) + 32) failure = 3;
    cpu.r[2] = (u64)(int64_t)-2;
    cpu.r[8] = (u64)exception_storage + 72;
    cpu.r[9] = 2;
    title_file_seek_ex_import(&cpu);
    if (!cpu.r[0] || ld64(exception_storage + 72) != (1ull << 32) + 30) failure = 4;
    st64(stack + 40, 0);
    cpu.r[2] = (u64)exception_storage + 80;
    cpu.r[8] = 8;
    cpu.r[9] = (u64)exception_storage + 96;
    title_read_file_import(&cpu);
    if (!cpu.r[0] || ld16(exception_storage + 80) != 0x4241 || ld32(exception_storage + 96) != 2) failure = 5;
    title_read_file_import(&cpu);
    if (!cpu.r[0] || ld32(exception_storage + 96)) failure = 6;
    cpu.r[2] = 0;
    cpu.r[8] = 0;
    cpu.r[9] = 0;
    title_file_seek_ex_import(&cpu);
    cpu.r[2] = (u64)exception_storage + 80;
    cpu.r[8] = 8;
    cpu.r[9] = (u64)exception_storage + 96;
    title_read_file_import(&cpu);
    if (cpu.r[0] || report.fileError != 995 || ld32(exception_storage + 96) ||
        ld16(exception_storage + 80) != 0x4241) failure = 7;
    title_files_finish();
    title_close_file_import(&cpu);
    if (cpu.r[0] || live || report.filesClosed != 1 || report.fileError != 6 || report.fileReads != 3) failure = 8;
    title_files = NULL;
    test_teb = NULL;
    return failure;
}

__declspec(dllexport) unsigned title_crt_stream_test(void) {
    unsigned live = 0, failure = 0;
    MetalCityTitleFileHost host = {&live, synthetic_open, synthetic_read, synthetic_close};
    MetalCityTitleStorageReport report = {0};
    TitleFileSession session = {.host = &host, .report = &report, .nextHandle = 0x10000};
    title_files = &session;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    u8 *name = exception_storage, *mode = name + 32, *dest = name + 64, *position = name + 80;
    memcpy(name, "fixture.bin", sizeof "fixture.bin");
    memcpy(mode, "wb", 3);
    cpu.r[1] = (u64)name;
    cpu.r[2] = (u64)mode;
    title_fopen_import(&cpu);
    if (cpu.r[0] || live || test_crt.crtErrno != 13) failure = 1;
    memcpy(mode, "rb", 3);
    title_fopen_import(&cpu);
    u64 stream = cpu.r[0];
    if (!stream || !live || title_find_file(stream)) failure = 2;
    cpu.r[1] = stream;
    cpu.r[2] = (u64)(int64_t)-2;
    cpu.r[8] = 2;
    title_fseeki64_import(&cpu);
    if (cpu.r[0]) failure = 3;
    title_ftelli64_import(&cpu);
    if (cpu.r[0] != (1ull << 32) + 30) failure = 4;
    cpu.r[2] = (u64)position;
    title_fgetpos_import(&cpu);
    if (cpu.r[0] || ld64(position) != (1ull << 32) + 30) failure = 5;
    cpu.r[1] = (u64)dest;
    cpu.r[2] = 2;
    cpu.r[8] = 2;
    cpu.r[9] = stream;
    title_fread_import(&cpu);
    if (cpu.r[0] != 1 || ld16(dest) != 0x4241) failure = 6;
    cpu.r[1] = stream;
    title_feof_import(&cpu);
    if (!cpu.r[0]) failure = 7;
    cpu.r[2] = (u64)position;
    title_fsetpos_import(&cpu);
    if (cpu.r[0]) failure = 8;
    title_feof_import(&cpu);
    if (cpu.r[0]) failure = 9;
    title_fgetc_import(&cpu); /* Fixture host rejects a one-byte read for error coverage. */
    if ((u32)cpu.r[0] != UINT32_MAX || test_crt.crtErrno != 4) failure = 10;
    title_ferror_import(&cpu);
    if (!cpu.r[0]) failure = 11;
    title_clearerr_import(&cpu);
    title_ferror_import(&cpu);
    if (cpu.r[0]) failure = 12;
    title_fclose_import(&cpu);
    if (cpu.r[0] || live) failure = 13;
    cpu.r[1] = (u64)name;
    cpu.r[2] = 0x8000;
    title_open_import(&cpu);
    u64 fd = cpu.r[0];
    if ((u32)fd == UINT32_MAX || !live || fd == stream) failure = 14;
    cpu.r[1] = fd;
    cpu.r[2] = (u64)(int64_t)-2;
    cpu.r[8] = 2;
    title_lseeki64_import(&cpu);
    if (cpu.r[0] != (1ull << 32) + 30) failure = 15;
    cpu.r[2] = (u64)dest;
    cpu.r[8] = 2;
    title_read_import(&cpu);
    if (cpu.r[0] != 2 || ld16(dest) != 0x4241) failure = 16;
    cpu.r[1] = stream;
    title_fclose_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || !live) failure = 17;
    title_files_finish();
    if (live || report.filesOpened != 2 || report.filesClosed != 2 || report.fileReads != 3) failure = 18;
    title_files = NULL;
    test_teb = NULL;
    return failure;
}

__declspec(dllexport) unsigned title_xmem_heap_test(void) {
    Cpu cpu = {0};
    cpu.r[1] = 16;
    cpu.r[2] = 5ull << 24;
    title_xmem_alloc_default_import(&cpu);
    u64 pointer = cpu.r[0];
    if (!pointer || pointer % 32 || !title_access(pointer, 16, 0xc0000000u, 0) ||
        title_access(pointer, 17, 0xc0000000u, 0)) return 1;
    cpu.r[1] = pointer;
    title_free_import(&cpu);
    if (!title_heap_bytes || title_heap_free_owned(pointer + 1, cpu.r[2]) ||
        title_heap_free_owned(pointer, 0)) return 2;
    title_xmem_free_default_import(&cpu);
    if (title_heap_bytes || title_access(pointer, 1, 0x40000000u, 0)) return 3;
    cpu.r[1] = 16;
    const u64 unsupported[] = {1ull << 33, 128ull << 16, 17ull << 24};
    for (unsigned i = 0; i < sizeof unsupported / sizeof *unsupported; ++i) {
        cpu.r[2] = unsupported[i];
        title_xmem_alloc_default_import(&cpu);
        if (cpu.r[0] || title_heap_bytes) return 4;
    }
    heap_releases = 0;
    return 0;
}

__declspec(dllexport) unsigned title_xmem_query_test(void) {
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    u64 address = title_heap_allocate(16, 1);
    if (!address) return 1;
    cpu.r[1] = UINT64_MAX;
    cpu.r[2] = address + 15;
    cpu.r[8] = (u64)exception_storage;
    title_xmem_virtual_query_import(&cpu);
    if (!cpu.r[0] || ld64(exception_storage) != address || ld64(exception_storage + 8) != address ||
        ld64(exception_storage + 24) != 16 || ld32(exception_storage + 32) != 0x1000 ||
        ld32(exception_storage + 36) != 4 || ld64(exception_storage + 48)) return 2;
    if (!title_heap_free_owned(address, UINT64_MAX)) return 3;
    title_xmem_virtual_query_import(&cpu);
    if (cpu.r[0] || ld32(test_teb + TITLE_TEB_ERROR) != 487) return 4;
    heap_releases = 0;
    test_teb = NULL;
    return 0;
}

typedef struct {
    u8 bytes[8192];
    u32 size, writes, syncs, opened, writable, failSync;
} TestScratch;

static u32 scratch_open(void *context, u32 index, const char *path, u32 write, u64 *size) {
    TestScratch *scratch = context;
    if (scratch->opened || index || (strcmp(path, "fixture.bin") && strcmp(path, ":stdout"))) return 5;
    if (!write && !scratch->size) return 2;
    scratch->opened = 1;
    scratch->writable = write;
    if (write) {
        scratch->size = 0;
        memset(scratch->bytes, 0, sizeof scratch->bytes);
    }
    *size = scratch->size;
    return 0;
}

static u32 scratch_write(void *context, u32 index, u64 at, const u8 *bytes, u32 count) {
    TestScratch *scratch = context;
    if (index || !scratch->opened || !scratch->writable || at > sizeof scratch->bytes ||
        count > sizeof scratch->bytes - at) return 29;
    memcpy(scratch->bytes + at, bytes, count);
    if (at + count > scratch->size) scratch->size = (u32)(at + count);
    ++scratch->writes;
    return 0;
}

static u32 scratch_read(void *context, u32 index, u64 at, u8 *bytes, u32 count, u32 *actual) {
    TestScratch *scratch = context;
    if (index || !scratch->opened || scratch->writable || at > scratch->size ||
        count > scratch->size - at) return 30;
    memcpy(bytes, scratch->bytes + at, count);
    *actual = count;
    return 0;
}

static u32 scratch_sync(void *context, u32 index) {
    TestScratch *scratch = context;
    if (index || !scratch->opened || !scratch->writable || scratch->failSync) return 29;
    ++scratch->syncs;
    return 0;
}

static u32 scratch_close(void *context, u32 index) {
    TestScratch *scratch = context;
    if (index || !scratch->opened) return 6;
    scratch->opened = 0;
    return 0;
}

__declspec(dllexport) unsigned title_standard_stream_test(void) {
    unsigned live = 0, failure = 0;
    TestScratch scratch = {0};
    MetalCityTitleFileHost host = {&live, synthetic_open, synthetic_read, synthetic_close};
    MetalCityTitleScratchHost writable = {&scratch, scratch_open, scratch_read, scratch_write, scratch_sync, scratch_close};
    MetalCityTitleStorageReport report = {0};
    TitleFileSession session = {.host = &host, .scratch = &writable, .report = &report};
    title_files = &session;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    void (*iob)(Cpu *) = title_import_adapters[TITLE_IMPORT_ACRT_IOB].handler;
    if (!iob) { failure = 11; goto cleanup; }

    cpu.r[1] = 1;
    iob(&cpu);
    u64 output = cpu.r[0];
    iob(&cpu);
    if (!output || cpu.r[0] != output || scratch.opened) { failure = 1; goto cleanup; }
    cpu.r[1] = 0;
    iob(&cpu);
    u64 input = cpu.r[0];
    cpu.r[1] = 2;
    iob(&cpu);
    if (!input || input == output || !cpu.r[0] || cpu.r[0] == input || cpu.r[0] == output) {
        failure = 2;
        goto cleanup;
    }
    cpu.r[1] = 3;
    iob(&cpu);
    if (cpu.r[0]) { failure = 3; goto cleanup; }
    cpu.r[1] = input;
    title_fgetc_import(&cpu);
    if (cpu.r[0] != UINT32_MAX) { failure = 4; goto cleanup; }
    title_feof_import(&cpu);
    if (cpu.r[0] != 1 || live || report.fileReads) { failure = 5; goto cleanup; }
    cpu.r[1] = 'A';
    cpu.r[2] = output;
    title_fputc_import(&cpu);
    if (cpu.r[0] != 'A' || scratch.opened) { failure = 6; goto cleanup; }
    cpu.r[1] = output;
    title_fflush_import(&cpu);
    if (cpu.r[0] || scratch.size != 1 || scratch.bytes[0] != 'A' || scratch.syncs != 1) {
        failure = 7;
        goto cleanup;
    }
    title_fclose_import(&cpu);
    if (cpu.r[0] || scratch.opened || report.filesOpened != 1 || report.filesClosed != 1) {
        failure = 8;
        goto cleanup;
    }
    cpu.r[1] = 1;
    iob(&cpu);
    if (cpu.r[0] != output || title_find_file_kind(output, TITLE_FILE_STREAM)) failure = 9;
cleanup:
    title_files_finish();
    title_files = NULL;
    test_teb = NULL;
    if (scratch.opened || live || report.filesOpened != report.filesClosed) return 10;
    return failure;
}

__declspec(dllexport) unsigned title_locale_test(const u16 *nativeTable, u32 mbMax, u32 codePage, u32 collatePage) {
    unsigned failure = 0;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    u8 *other = critical_tebs[0];
    title_locale_lock_import(&cpu);
    title_locale_lock_import(&cpu);
    if (title_locale_take(other, 0) || title_locale_drop(other)) { failure = 1; goto cleanup; }
    title_locale_unlock_import(&cpu);
    if (title_locale_take(other, 0)) { failure = 2; goto cleanup; }
    title_locale_unlock_import(&cpu);
    if (!title_locale_take(other, 0) || !title_locale_drop(other)) { failure = 3; goto cleanup; }

    title_locale_pctype_import(&cpu);
    if (memcmp((const u16 *)cpu.r[0] - 1, nativeTable - 1, 257 * sizeof(u16))) { failure = 4; goto cleanup; }
    title_locale_codepage_import(&cpu);
    if (cpu.r[0] != codePage || cpu.r[0] != collatePage) { failure = 5; goto cleanup; }
    title_locale_mb_max_import(&cpu);
    if (cpu.r[0] != mbMax) { failure = 6; goto cleanup; }
    title_locale_names_import(&cpu);
    const u64 *names = (const u64 *)cpu.r[0];
    for (unsigned i = 0; i < 6; ++i)
        if (names[i]) { failure = 7; goto cleanup; }
    title_localeconv_import(&cpu);
    const u8 *conv = (const u8 *)cpu.r[0];
    if (strcmp((const char *)ld64(conv), ".") || strcmp((const char *)ld64(conv + 8), "") ||
        conv[80] != 127 || ld16((const void *)ld64(conv + 88)) != '.') { failure = 8; goto cleanup; }

    cpu.r[2] = (u64)exception_storage;
    memcpy(exception_storage, "POSIX", sizeof "POSIX");
    title_setlocale_import(&cpu);
    if (!cpu.r[0] || strcmp((const char *)cpu.r[0], "C")) { failure = 9; goto cleanup; }
    memcpy(exception_storage, "unsupported", sizeof "unsupported");
    title_setlocale_import(&cpu);
    if (cpu.r[0]) { failure = 10; goto cleanup; }
    title_locale_lock_import(&cpu);
    title_locale_reset();
    if (!title_locale_take(other, 0) || !title_locale_drop(other)) failure = 11;
cleanup:
    title_locale_reset();
    test_teb = NULL;
    return failure;
}

__declspec(dllexport) unsigned title_crt_writable_test(void) {
    unsigned live = 0, failure = 0;
    TestScratch scratch = {0};
    MetalCityTitleFileHost host = {&live, synthetic_open, synthetic_read, synthetic_close};
    MetalCityTitleScratchHost writable = {&scratch, scratch_open, scratch_read, scratch_write, scratch_sync, scratch_close};
    MetalCityTitleStorageReport report = {0};
    TitleFileSession session = {.host = &host, .scratch = &writable, .report = &report, .nextHandle = 0x10000};
    title_files = &session;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    u8 *name = exception_storage, *mode = name + 48, *data = name + 64;
    memcpy(mode, "wb", 3);
    cpu.r[1] = (u64)name;
    cpu.r[2] = (u64)mode;
    memcpy(name, "G:\\fixture.bin", sizeof "G:\\fixture.bin");
    title_fopen_import(&cpu);
    if (cpu.r[0] || live || test_crt.crtErrno != 13) failure = 1;
    memcpy(name, "T:\\..\\fixture.bin", sizeof "T:\\..\\fixture.bin");
    title_fopen_import(&cpu);
    if (cpu.r[0] || scratch.opened || test_crt.crtErrno != 22) failure = 2;
    memcpy(name, "T:\\fixture.bin", sizeof "T:\\fixture.bin");
    title_fopen_import(&cpu);
    u64 stream = cpu.r[0];
    if (!stream || !scratch.opened) { failure = 3; goto cleanup; }
    cpu.r[1] = stream;
    cpu.r[2] = 1ull << 32;
    cpu.r[8] = 0;
    title_fseeki64_import(&cpu);
    if (cpu.r[0]) failure = 4;
    title_ftelli64_import(&cpu);
    if (cpu.r[0] != 1ull << 32) failure = 5;
    cpu.r[1] = 'A';
    cpu.r[2] = stream;
    title_fputc_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || test_crt.crtErrno != 28 || scratch.writes) failure = 6;
    cpu.r[1] = stream;
    title_clearerr_import(&cpu);
    cpu.r[2] = 4097;
    title_fseeki64_import(&cpu);
    if (cpu.r[0]) failure = 7;
    memcpy(data, "DATA", 4);
    cpu.r[1] = (u64)data;
    cpu.r[2] = 2;
    cpu.r[8] = 2;
    cpu.r[9] = stream;
    title_fwrite_import(&cpu);
    if (cpu.r[0] != 2 || scratch.writes) failure = 8;
    cpu.r[1] = stream;
    scratch.failSync = 1;
    title_fflush_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || scratch.writes != 1 || scratch.syncs) failure = 9;
    title_ferror_import(&cpu);
    if (!cpu.r[0]) failure = 10;
    scratch.failSync = 0;
    title_fflush_import(&cpu);
    if (cpu.r[0] || scratch.writes != 1 || scratch.syncs != 1) failure = 11;
    title_fclose_import(&cpu);
    if (cpu.r[0] || scratch.opened) failure = 12;
    memcpy(mode, "rb", 3);
    cpu.r[1] = (u64)name;
    cpu.r[2] = (u64)mode;
    title_fopen_import(&cpu);
    stream = cpu.r[0];
    if (!stream || !scratch.opened) { failure = 13; goto cleanup; }
    cpu.r[1] = stream;
    cpu.r[2] = (u64)(int64_t)-4;
    cpu.r[8] = 2;
    title_fseeki64_import(&cpu);
    if (cpu.r[0]) failure = 14;
    memset(data, 0, 4);
    cpu.r[1] = (u64)data;
    cpu.r[2] = 1;
    cpu.r[8] = 4;
    cpu.r[9] = stream;
    title_fread_import(&cpu);
    if (cpu.r[0] != 4 || memcmp(data, "DATA", 4)) failure = 15;
cleanup:
    title_files_finish();
    if (scratch.opened || live || report.filesOpened != report.filesClosed) failure = 16;
    title_files = NULL;
    test_teb = NULL;
    return failure;
}

__declspec(dllexport) unsigned title_process_state_test(u32 pid, u32 startupBytes) {
    TitleProcessState process = {0};
    Cpu cpu = {0};
    test_teb = test_crt.teb;
    cpu.gs_base = (u64)test_crt.teb;
    test_pid = pid;
    if (title_process_initialize(&process, &test_crt, "../file.exe", 0x10000)) return 1;
    if (!title_process_initialize(&process, &test_crt, "example game.exe", 0x10000) ||
        ld64(test_crt.teb + 0x60) != (u64)process.peb || ld64(process.peb + 0x10) != 0x10000)
        return 2;
    title_command_line_a_import(&cpu);
    const char expected[] = "\"example game.exe\"";
    if (cpu.r[0] != (u64)process.command || memcmp(process.command, expected, sizeof expected)) return 3;
    title_command_line_w_import(&cpu);
    if (cpu.r[0] != (u64)process.commandWide) return 4;
    for (unsigned i = 0; i < sizeof expected; ++i)
        if (process.commandWide[i] != (u16)(unsigned char)expected[i]) return 5;
    cpu.r[1] = UINT64_MAX;
    title_get_process_id_import(&cpu);
    if (cpu.r[0] != pid) return 6;
    cpu.r[1] = 4;
    title_get_process_id_import(&cpu);
    if (cpu.r[0] || ld32(test_crt.teb + TITLE_TEB_ERROR) != 6) return 7;
    memset(exception_storage, 0x7f, sizeof exception_storage);
    cpu.r[1] = (u64)exception_storage;
    title_startup_info_w_import(&cpu);
    if (startupBytes != 104 || ld32(exception_storage) != startupBytes) return 8;
    for (unsigned i = 4; i < startupBytes; ++i)
        if (exception_storage[i]) return 9;
    if (exception_storage[startupBytes] != 0x7f) return 10;
    cpu.r[1] = UINT64_MAX;
    cpu.r[2] = 1;
    title_set_priority_boost_import(&cpu);
    if (!cpu.r[0]) return 12;
    cpu.r[2] = (u64)exception_storage;
    title_get_priority_boost_import(&cpu);
    if (!cpu.r[0] || ld32(exception_storage) != 1) return 13;
    cpu.r[1] = 7;
    title_get_priority_boost_import(&cpu);
    if (cpu.r[0] || ld32(test_crt.teb + TITLE_TEB_ERROR) != 6) return 14;
    cpu.r[1] = UINT64_MAX;
    cpu.r[2] = 0;
    title_set_priority_boost_import(&cpu);
    if (!cpu.r[0] || process.priorityBoostDisabled) return 15;
    title_process_clear(&test_crt);
    test_teb = NULL;
    title_command_line_a_import(&cpu);
    if (cpu.r[0] || ld64(test_crt.teb + 0x60) || title_main_base()) return 11;
    return 0;
}

__declspec(dllexport) unsigned title_expanded_crt_test(void) {
    Cpu cpu = {0};
    cpu.gs_base = (u64)test_crt.teb;
    heap_secondary_enabled = 1;
    cpu.r[1] = 8;
    title_malloc_import(&cpu);
    u64 original = cpu.r[0];
    if (!original) return 1;
    st64((u8 *)original, 0x1122334455667788ull);
    cpu.r[1] = original;
    cpu.r[2] = 16;
    title_realloc_import(&cpu);
    u64 grown = cpu.r[0];
    if (!grown || ld64((const u8 *)grown) != 0x1122334455667788ull ||
        title_access(original, 1, 0x40000000u, 0)) return 2;
    cpu.r[1] = grown;
    cpu.r[2] = UINT64_MAX;
    title_realloc_import(&cpu);
    if (cpu.r[0] || test_crt.crtErrno != 12 ||
        !title_access(grown, 16, 0x80000000u, 0)) return 3;
    title_errno_import(&cpu);
    if (cpu.r[0] != (u64)&test_crt.crtErrno) return 4;
    cpu.r[2] = 0;
    title_realloc_import(&cpu);
    heap_secondary_enabled = 0;
    if (cpu.r[0] || title_heap_bytes || heap_secondary_in_use) return 5;
    test_image = title_image;
    memcpy(title_image, "Alpha9\0!9\0alpha9\0", 17);
    cpu.r[1] = (u64)title_image;
    title_strlen_import(&cpu);
    if (cpu.r[0] != 6) return 6;
    cpu.r[2] = (u64)title_image + 7;
    title_strcspn_import(&cpu);
    if (cpu.r[0] != 5) return 7;
    cpu.r[2] = (u64)title_image + 10;
    title_stricmp_import(&cpu);
    if (cpu.r[0]) return 8;
    cpu.r[1] = (u64)title_image;
    title_counter_frequency_import(&cpu);
    if (!cpu.r[0] || ld64(title_image) != 1000000000ull) return 9;
    test_image = NULL;
    return 0;
}

__declspec(dllexport) u32 title_character_test(u32 mode, u32 character) {
    static void (*const cases[])(Cpu *) = {
        title_isupper_import, title_islower_import, title_isdigit_import, title_isspace_import,
        title_isxdigit_import, title_isalpha_import, title_isalnum_import,
        title_tolower_import, title_toupper_import,
    };
    Cpu cpu = {0};
    cpu.r[1] = character;
    if (mode < sizeof cases / sizeof *cases) cases[mode](&cpu);
    return (u32)cpu.r[0];
}

__declspec(dllexport) unsigned title_pointer_cookie_test(void) {
    Cpu cpu = {0};
    test_teb = test_crt.teb;
    cpu.gs_base = (u64)test_teb;
    const u64 inputs[] = {0, 1, (u64)test_teb, UINT64_MAX};
    const u64 cookies[] = {0x172b33213a091680ull, 0x34fefade123bafffull, 0x6691abcd83da55b5ull};
    u64 firstNull = 0;
    for (unsigned session = 0; session < sizeof cookies / sizeof cookies[0]; ++session) {
        title_pointer_cookie_set(cookies[session]);
        for (unsigned i = 0; i < sizeof inputs / sizeof inputs[0]; ++i) {
            cpu.r[1] = inputs[i];
            title_encode_pointer_import(&cpu);
            u64 encoded = cpu.r[0];
            title_encode_pointer_import(&cpu);
            if (encoded != cpu.r[0]) return 1;
            cpu.r[1] = encoded;
            title_decode_pointer_import(&cpu);
            if (cpu.r[0] != inputs[i]) return 2;
            if (!i && (!encoded || (session && encoded == firstNull))) return 3;
            if (!i && !session) firstNull = encoded;
        }
    }
    cpu.gs_base = 0;
    title_encode_pointer_import(&cpu);
    if (cpu.r[0]) return 4;
    title_pointer_cookie_set(0);
    cpu.gs_base = (u64)test_teb;
    title_decode_pointer_import(&cpu);
    return cpu.r[0] ? 5 : 0;
}

__declspec(dllexport) unsigned title_narrow_arguments_test(void) {
    Cpu cpu = {0};
    title_narrow_arguments_reset();
    cpu.r[1] = 1;
    title_configure_narrow_argv_import(&cpu);
    if (cpu.r[0] != 22 || title_narrow_arguments.current) return 1;
    cpu.gs_base = (u64)test_crt.teb;
    cpu.r[1] = 0;
    title_configure_narrow_argv_import(&cpu);
    if (cpu.r[0] || title_narrow_arguments.count || title_narrow_arguments.current) return 2;
    for (u32 mode = 1; mode <= 2; ++mode) {
        cpu.r[1] = mode;
        title_configure_narrow_argv_import(&cpu);
        if (cpu.r[0]) return 3;
        title_narrow_argc_slot_import(&cpu);
        if (!cpu.r[0] || ld32((void *)cpu.r[0]) != 1) return 4;
        title_narrow_argv_slot_import(&cpu);
        u64 vector = cpu.r[0] ? ld64((void *)cpu.r[0]) : 0;
        if (!vector || ld64((void *)(vector + 8))) return 5;
        u64 first = ld64((void *)vector);
        if (first != (u64)title_narrow_arguments.program ||
            !title_export_name_equal((const char *)first, TITLE_GUEST_PROGRAM)) return 6;
    }
    test_crt.crtErrno = 0;
    cpu.r[1] = 3;
    title_configure_narrow_argv_import(&cpu);
    if (cpu.r[0] != 22 || test_crt.crtErrno != 22 || title_narrow_arguments.count != 1) return 7;
    title_narrow_arguments_reset();
    return title_narrow_arguments.current || title_narrow_arguments.count ? 8 : 0;
}

__declspec(dllexport) unsigned title_narrow_environment_test(void) {
    Cpu cpu = {0};
    title_narrow_environment_reset();
    title_init_narrow_environment_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || title_narrow_environment.initialized) return 1;
    cpu.gs_base = (u64)test_crt.teb;
    title_init_narrow_environment_import(&cpu);
    if (cpu.r[0]) return 2;
    title_get_initial_narrow_environment_import(&cpu);
    u64 initial = cpu.r[0];
    if (!initial || ld64((const void *)initial)) return 3;
    title_narrow_environment_slot_import(&cpu);
    u64 *current = (u64 *)cpu.r[0];
    if (!current || *current != initial) return 4;
    u64 replacement[1] = {0};
    *current = (u64)replacement;
    title_init_narrow_environment_import(&cpu);
    if (cpu.r[0] || *current != (u64)replacement) return 5;
    title_get_initial_narrow_environment_import(&cpu);
    if (cpu.r[0] != initial || ld64((const void *)initial)) return 6;
    title_narrow_environment_reset();
    title_narrow_environment_slot_import(&cpu);
    return cpu.r[0] == (u64)current && *current == initial ? 0 : 7;
}

__declspec(dllexport) u64 title_atol_test(const char *text, u32 width, u32 initialErrno) {
    Cpu cpu = {0};
    test_image = title_image;
    memset(title_image, '9', sizeof title_image);
    if (text && width <= 32) {
        memcpy(title_image + sizeof title_image - width, text, width);
        cpu.r[1] = (u64)(title_image + sizeof title_image - width);
    }
    test_crt.crtErrno = initialErrno;
    cpu.gs_base = (u64)test_crt.teb;
    title_atol_import(&cpu);
    test_image = NULL;
    return ((u64)test_crt.crtErrno << 32) | (u32)cpu.r[0];
}

/* Windows harness exercises the production ownership and recursion logic
 * with a portable lock backend and two concurrent ctypes callers. */
static u8 critical_host_lock[TITLE_CS_LIMIT];
static int title_critical_host_init(unsigned index) { critical_host_lock[index] = 0; return 1; }
static int title_critical_host_enter(unsigned index) {
    while (__atomic_test_and_set(&critical_host_lock[index], __ATOMIC_ACQUIRE)) {}
    return 1;
}
static int title_critical_host_try(unsigned index) {
    return !__atomic_test_and_set(&critical_host_lock[index], __ATOMIC_ACQUIRE);
}
static void title_critical_host_leave(unsigned index) { __atomic_clear(&critical_host_lock[index], __ATOMIC_RELEASE); }
static void title_critical_host_destroy(unsigned index) { (void)index; }

__declspec(dllexport) unsigned title_critical_test_init(void) {
    Cpu cpu = {0};
    title_teb_initialize(critical_tebs[0], 1, 101);
    title_teb_initialize(critical_tebs[1], 1, 102);
    critical_counter = 0;
    cpu.gs_base = (u64)critical_tebs[0];
    cpu.r[1] = (u64)critical_memory;
    title_critical_init_import(&cpu);
    return (unsigned)cpu.r[0];
}

__declspec(dllexport) void title_critical_test_worker(unsigned owner) {
    if (owner >= 2) __builtin_trap();
    Cpu cpu = {0};
    cpu.gs_base = (u64)critical_tebs[owner];
    cpu.r[1] = (u64)critical_memory;
    for (unsigned i = 0; i < 8192; ++i) {
        title_critical_enter_import(&cpu);
        title_critical_enter_import(&cpu);
        ++critical_counter;
        title_critical_leave_import(&cpu);
        title_critical_leave_import(&cpu);
    }
}

__declspec(dllexport) unsigned title_critical_test_finish(void) {
    Cpu cpu = {0};
    cpu.gs_base = (u64)critical_tebs[0];
    cpu.r[1] = (u64)critical_memory;
    if (ld64(critical_memory + 8) || ld64(critical_memory + 16)) return 0;
    title_critical_delete_import(&cpu);
    if (title_critical_find(critical_memory) != TITLE_CS_LIMIT) return 0;
    title_critical_reset();
    return critical_counter;
}

__declspec(dllexport) unsigned title_crt_thread_isolation_test(unsigned owner) {
    TitleThreadContext thread = {0};
    Cpu cpu = {.gs_base = (u64)thread.teb};
    if (owner >= 2 || test_worker_crt) return 1;
    test_worker_crt = &thread;
    unsigned failed = 0;
    for (unsigned i = 0; i < 8192; ++i) {
        u32 value = owner * 10000 + i;
        cpu.r[1] = value;
        title_set_errno_import(&cpu);
        title_errno_import(&cpu);
        if (cpu.r[0] != (u64)&thread.crtErrno || thread.crtErrno != value) {
            failed = 2;
            break;
        }
    }
    test_worker_crt = NULL;
    return failed;
}

static const TitleNamedExport test_exports[] = {{"Ab", 7, 32}, {NULL, 8, 64}};
static int test_module_has_tls;

static int title_module_at(unsigned index, TitleModule *module) {
    if (index || !test_image) return 0;
    *module = (TitleModule){"Test.dll", test_exports, 2, (u64)test_image, 64, 1, 32, test_module_has_tls};
    return 1;
}

static unsigned test_module_references;

static int title_module_retain(unsigned index, u64 base) {
    if (index || !test_image || base != (u64)test_image || test_module_references == UINT32_MAX) return 0;
    ++test_module_references;
    return 1;
}

static int title_module_release(unsigned index, u64 base) {
    if (index || !test_image || base != (u64)test_image || !test_module_references) return 0;
    --test_module_references;
    return 1;
}

static u64 title_export_address(const TitleModule *module, u32 rva) {
    return test_image && module->base == (u64)test_image && (rva == 32 || rva == 64) ? module->base + rva : 0;
}

static unsigned test_initializer_calls, test_initializer_trace;
static Cpu *test_exit_cpu;

static int title_callback_available(const Cpu *cpu, u64 address) {
    u64 base = (u64)test_image;
    return test_image && title_active_teb(cpu) &&
           (address == base + 32 || address == base + 40 || address == base + 48);
}

static u32 title_call_initializer(u64 address) {
    unsigned item = (unsigned)((address - (u64)test_image - 32) / 8) + 1;
    ++test_initializer_calls;
    test_initializer_trace = test_initializer_trace * 10 + item;
    if (item == 2 && test_exit_cpu) {
        test_exit_cpu->r[1] = (u64)test_image + 48;
        title_crt_atexit_import(test_exit_cpu);
        title_cexit_import(test_exit_cpu);
    }
    return item == 2 ? 19 : 0;
}

static unsigned test_new_calls;
static unsigned test_invalid_calls;
static u64 test_invalid_target;
static u32 test_fast_fail;

static void title_call_invalid_parameter(u64 address, const u64 *arguments) {
    if (arguments[0] || arguments[1] || arguments[2] || arguments[3] || arguments[4]) __builtin_trap();
    ++test_invalid_calls;
    test_invalid_target = address;
}

static void title_crt_fast_fail(Cpu *cpu, u32 status) {
    (void)cpu;
    test_fast_fail = status;
}

__declspec(dllexport) unsigned title_invalid_parameter_test(void) {
    test_image = title_image;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    title_invalid_parameter_handler = 0;
    test_invalid_calls = test_fast_fail = 0;
    title_invalid_parameter_noinfo_import(&cpu);
    if (test_fast_fail != 0xc0000409u || test_invalid_calls || test_crt.crtErrno != 22) return 1;
    cpu.r[1] = (u64)test_image + 32;
    title_set_invalid_parameter_handler_import(&cpu);
    if (cpu.r[0]) return 2;
    cpu.r[1] = (u64)test_image + 40;
    title_set_thread_local_invalid_parameter_handler_import(&cpu);
    if (cpu.r[0]) return 3;
    test_fast_fail = 0;
    title_invalid_parameter_noinfo_import(&cpu);
    if (test_fast_fail || test_invalid_calls != 1 || test_invalid_target != (u64)test_image + 40) return 4;
    cpu.r[1] = 0;
    title_set_thread_local_invalid_parameter_handler_import(&cpu);
    if (cpu.r[0] != (u64)test_image + 40) return 5;
    title_invalid_parameter_noinfo_noreturn_import(&cpu);
    if (test_fast_fail != 0xc0000409u || test_invalid_calls != 2 || test_invalid_target != (u64)test_image + 32) return 6;
    title_invoke_watson_import(&cpu);
    if (test_invalid_calls != 2 || test_fast_fail != 0xc0000409u) return 7;
    title_current_thread_import(&cpu);
    cpu.r[1] = cpu.r[0];
    cpu.r[2] = 2;
    title_set_thread_priority_import(&cpu);
    if (!cpu.r[0]) return 8;
    title_get_thread_priority_import(&cpu);
    if (cpu.r[0] != 2) return 9;
    cpu.r[1] = 4;
    title_get_thread_priority_import(&cpu);
    if (cpu.r[0] != INT32_MAX || ld32(test_teb + TITLE_TEB_ERROR) != 6) return 10;
    test_crt.threadPriority = 0;
    title_invalid_parameter_handler = 0;
    test_teb = NULL;
    test_image = NULL;
    return 0;
}

__declspec(dllexport) unsigned title_secure_string_test(void) {
    u8 *dest = exception_storage, *source = dest + 64;
    Cpu cpu = {.gs_base = (u64)test_crt.teb};
    test_teb = test_crt.teb;
    memset(dest, 0, 128);
    st16(source, 0x03a9);
    cpu.r[1] = (u64)dest;
    cpu.r[2] = 4;
    cpu.r[8] = (u64)source;
    title_wcs_cpy_s_import(&cpu);
    if (cpu.r[0] || ld16(dest) != 0x03a9 || ld16(dest + 2)) return 1;
    title_wcs_cat_s_import(&cpu);
    if (cpu.r[0] || ld16(dest + 2) != 0x03a9 || ld16(dest + 4)) return 2;
    memcpy(source, "abcd", 5);
    cpu.r[2] = 3;
    cpu.r[9] = UINT64_MAX;
    title_strn_cpy_s_import(&cpu);
    if (cpu.r[0] != 80 || memcmp(dest, "ab", 3)) return 3;
    cpu.r[9] = 4;
    test_fast_fail = 0;
    title_strn_cpy_s_import(&cpu);
    if (cpu.r[0] != 34 || dest[0] || test_crt.crtErrno != 34 || test_fast_fail != 0xc0000409u) return 4;
    cpu.r[2] = 8;
    dest[0] = 'Z';
    dest[1] = 0;
    title_str_cat_s_import(&cpu);
    if (cpu.r[0] || memcmp(dest, "Zabcd", 6)) return 5;
    test_teb = NULL;
    return 0;
}

__declspec(dllexport) unsigned title_onexit_registration_test(void) {
    test_image = title_image;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    u8 *table = exception_storage;
    u64 callbacks = title_heap_allocate(16, 1);
    if (!callbacks) return 1;
    st64(table, callbacks);
    st64(table + 8, callbacks);
    st64(table + 16, callbacks + 16);
    cpu.r[1] = (u64)table;
    cpu.r[2] = (u64)test_image + 32;
    title_register_onexit_import(&cpu);
    if (cpu.r[0] || ld64(table + 8) != callbacks + 8) return 2;
    cpu.r[2] = (u64)test_image + 40;
    title_register_onexit_import(&cpu);
    if (cpu.r[0] || ld64(table + 8) != callbacks + 16) return 3;
    title_register_onexit_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX) return 4;
    test_initializer_calls = test_initializer_trace = 0;
    title_execute_onexit_import(&cpu);
    if (cpu.r[0] || test_initializer_calls != 2 || test_initializer_trace != 21 ||
        ld64(table) || ld64(table + 8) || ld64(table + 16) || title_heap_bytes) return 5;
    test_teb = NULL;
    test_image = NULL;
    heap_releases = 0;
    return 0;
}

static u64 test_new_bytes;
static u64 test_new_release;

static u32 title_call_new_handler(u64 address, u64 bytes) {
    if (address != (u64)test_image + 32) __builtin_trap();
    ++test_new_calls;
    test_new_bytes = bytes;
    if (test_new_release) {
        title_heap_free_owned(test_new_release, UINT64_MAX);
        test_new_release = 0;
    }
    return 1;
}

__declspec(dllexport) unsigned title_new_handler_test(void) {
    test_image = title_image;
    test_teb = test_crt.teb;
    Cpu cpu = {.gs_base = (u64)test_teb};
    title_new_reset();
    test_new_calls = 0;
    title_callnewh_import(&cpu);
    if (cpu.r[0]) return 1;
    cpu.r[1] = (u64)test_image + 32;
    title_set_new_handler_import(&cpu);
    if (cpu.r[0]) return 2;
    title_query_new_handler_import(&cpu);
    if (cpu.r[0] != cpu.r[1]) return 3;
    cpu.r[1] = 2;
    title_set_new_mode_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || test_crt.crtErrno != 22) return 4;
    cpu.r[1] = 1;
    title_set_new_mode_import(&cpu);
    if (cpu.r[0]) return 5;
    title_query_new_mode_import(&cpu);
    if (cpu.r[0] != 1) return 6;
    cpu.r[1] = 16;
    title_malloc_import(&cpu);
    test_new_release = cpu.r[0];
    if (!test_new_release) return 7;
    title_malloc_import(&cpu);
    if (!cpu.r[0] || test_new_calls != 1 || test_new_bytes != 16 || test_new_release) return 8;
    cpu.r[1] = cpu.r[0];
    title_free_import(&cpu);
    cpu.r[1] = UINT64_MAX;
    title_malloc_import(&cpu);
    if (cpu.r[0] || test_new_calls != 9 || test_crt.crtErrno != 12 || title_heap_bytes) return 9;
    title_new_reset();
    title_query_new_mode_import(&cpu);
    if (cpu.r[0]) return 10;
    title_query_new_handler_import(&cpu);
    test_teb = NULL;
    test_image = NULL;
    heap_releases = 0;
    return cpu.r[0] != 0;
}

__declspec(dllexport) unsigned title_crt_exit_test(void) {
    Cpu cpu = {0};
    test_image = title_image;
    cpu.gs_base = (u64)test_crt.teb;
    test_teb = test_crt.teb;
    title_crt_exit_reset();
    cpu.r[1] = 1;
    title_crt_atexit_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || test_crt.crtErrno != 22) return 1;
    for (unsigned i = 0; i < 2; ++i) {
        cpu.r[1] = (u64)test_image + 32 + i * 8;
        title_crt_atexit_import(&cpu);
        if (cpu.r[0]) return 2;
    }
    test_initializer_calls = test_initializer_trace = 0;
    test_exit_cpu = &cpu;
    title_cexit_import(&cpu);
    test_exit_cpu = NULL;
    if (test_initializer_calls != 3 || test_initializer_trace != 231 ||
        title_crt_exit.count || title_crt_exit.running) return 3;
    title_cexit_import(&cpu);
    if (test_initializer_calls != 3) return 4;
    cpu.r[1] = (u64)test_image + 32;
    for (unsigned i = 0; i < TITLE_INITIALIZER_LIMIT; ++i) {
        title_crt_atexit_import(&cpu);
        if (cpu.r[0]) return 5;
    }
    title_crt_atexit_import(&cpu);
    if ((u32)cpu.r[0] != UINT32_MAX || test_crt.crtErrno != 12) return 6;
    title_crt_exit_reset();
    return title_crt_exit.count != 0 ? 7 : 0;
}

static u64 test_fls_callback_total;

static void title_call_fls_callback(u64 target, u64 value) {
    if (target == (u64)test_image + 32) test_fls_callback_total += value;
}

static Cpu *test_filter_cpu;
static unsigned test_filter_called;
static u32 test_filter_answer;

static u32 title_call_exception_filter(u64 target, u64 pointers) {
    if (target != (u64)test_image + 32 || pointers != (u64)exception_storage) return 7;
    ++test_filter_called;
    title_unhandled_exception_filter_import(test_filter_cpu);
    if (test_filter_cpu->r[0] != 1) return 7;
    u8 *context = (u8 *)ld64(exception_storage + 8);
    st64(context + TITLE_CONTEXT_RIP, 123);
    return test_filter_answer;
}

__declspec(dllexport) unsigned title_exception_filter_test(void) {
    Cpu cpu = {0};
    test_image = title_image;
    test_teb = test_crt.teb;
    cpu.gs_base = (u64)test_teb;
    title_exception_filters_reset();
    memset(exception_storage, 0, sizeof exception_storage);
    u64 base = (u64)exception_storage;
    st64(exception_storage, base + 16);
    st64(exception_storage + 8, base + 0xb0);
    cpu.r[1] = base;
    title_unhandled_exception_filter_import(&cpu);
    if (cpu.r[0] != 1) return 1;
    cpu.r[1] = (u64)test_image + 32;
    title_set_unhandled_filter_import(&cpu);
    if (cpu.r[0]) return 2;
    cpu.r[1] = (u64)test_image + 40;
    title_set_unhandled_filter_import(&cpu);
    if (cpu.r[0] != (u64)test_image + 32) return 3;
    cpu.r[1] = (u64)test_image + 32;
    title_set_unhandled_filter_import(&cpu);
    if (cpu.r[0] != (u64)test_image + 40) return 4;
    cpu.r[1] = 3;
    title_set_unhandled_filter_import(&cpu);
    if (cpu.r[0] || ld32(test_teb + TITLE_TEB_ERROR) != 87) return 5;
    test_filter_cpu = &cpu;
    test_filter_called = 0;
    const u32 answers[] = {UINT32_MAX, 0, 1};
    for (unsigned i = 0; i < sizeof answers / sizeof answers[0]; ++i) {
        test_filter_answer = answers[i];
        cpu.r[1] = base;
        title_unhandled_exception_filter_import(&cpu);
        if (cpu.r[0] != (answers[i] ? answers[i] : 1) || test_filter_called != i + 1 ||
            ld64(exception_storage + 0xb0 + TITLE_CONTEXT_RIP) != 123) return 6;
    }
    test_filter_cpu = NULL;
    st32(exception_storage + 16 + 24, 16);
    title_unhandled_exception_filter_import(&cpu);
    if (cpu.r[0] || test_filter_called != 3) return 7;
    cpu.r[1] = 0;
    title_set_unhandled_filter_import(&cpu);
    if (cpu.r[0] != (u64)test_image + 32 || title_unhandled_filter) return 8;
    return 0;
}

__declspec(dllexport) unsigned title_thread_notices_test(void) {
    Cpu cpu = {0};
    test_image = title_image;
    cpu.gs_base = (u64)test_crt.teb;
    test_teb = test_crt.teb;
    u64 base = (u64)test_image;
    title_thread_notices_reset();
    if (title_thread_notice_target(0) != base + 32 || title_thread_notice_target(1)) return 1;
    cpu.r[1] = base + 1;
    title_disable_thread_calls_import(&cpu);
    if (cpu.r[0] || ld32(test_crt.teb + TITLE_TEB_ERROR) != 6 ||
        title_thread_notice_target(0) != base + 32) return 2;
    cpu.r[1] = base;
    test_module_has_tls = 1;
    title_disable_thread_calls_import(&cpu);
    if (cpu.r[0] || ld32(test_crt.teb + TITLE_TEB_ERROR) != 207) return 3;
    test_module_has_tls = 0;
    for (unsigned attempt = 0; attempt < 2; ++attempt) {
        title_disable_thread_calls_import(&cpu);
        if (cpu.r[0] != 1 || title_thread_notice_target(0)) return 4;
    }
    if (ld32(test_crt.teb + TITLE_TEB_ERROR) != 207) return 5;
    title_thread_notices_reset();
    return title_thread_notice_target(0) != base + 32 ? 6 : 0;
}

__declspec(dllexport) unsigned title_system_imports_test(u64 native_filetime, u32 native_pid) {
    Cpu cpu = {0};
    u64 base = (u64)title_image;
    test_image = title_image;
    memset(title_image, 0, sizeof title_image);
    if (native_filetime < 116444736000000000ull ||
        native_filetime - 116444736000000000ull > (UINT64_MAX - 99) / 100) return 1;
    test_realtime = (native_filetime - 116444736000000000ull) * 100 + 99;
    test_pid = native_pid;
    test_counter = (1ull << 40) + 71;

    cpu.r[1] = base + 24;
    title_import_adapters[TITLE_IMPORT_COUNTER].handler(&cpu);
    if (cpu.r[0] != 1 || ld64(title_image + 24) != test_counter) return 2;
    ++test_counter;
    title_counter_import(&cpu);
    if (cpu.r[0] != 1 || ld64(title_image + 24) != test_counter) return 3;
    const u64 invalid_counter[] = {0, base - 8, base + 25, base + 32, base + 64, UINT64_MAX};
    for (unsigned i = 0; i < sizeof invalid_counter / sizeof invalid_counter[0]; ++i) {
        cpu.r[1] = invalid_counter[i];
        title_counter_import(&cpu);
        if (cpu.r[0] || ld64(title_image + 24) != test_counter) return 4;
    }
    u64 last_counter = test_counter;
    test_counter = UINT64_MAX;
    cpu.r[1] = base;
    title_counter_import(&cpu);
    if (cpu.r[0] || ld64(title_image)) return 5;

    cpu.r[1] = base + 4;
    cpu.r[0] = 123;
    title_import_adapters[TITLE_IMPORT_FILETIME].handler(&cpu);
    if (cpu.r[0] != 123 || ld64(title_image + 4) != native_filetime ||
        ld32(title_image) || ld32(title_image + 12)) return 6;
    cpu.r[1] = base + 28;
    title_filetime_import(&cpu);
    if (cpu.r[0] != 123 || ld64(title_image + 24) != last_counter || ld64(title_image + 32)) return 7;
    cpu.r[1] = base + 16;
    test_realtime = UINT64_MAX;
    title_filetime_import(&cpu);
    if (cpu.r[0] != 123 || ld64(title_image + 16)) return 8;

    cpu.r[0] = UINT64_MAX;
    title_import_adapters[TITLE_IMPORT_PROCESS_ID].handler(&cpu);
    if (!native_pid || cpu.r[0] != native_pid) return 9;
    test_pid = 0xfedcba98u;
    title_process_id_import(&cpu);
    if (cpu.r[0] != 0xfedcba98u) return 10;

    st32(title_image + 92, 0xdeadbeefu);
    cpu.r[1] = base + 16;
    cpu.r[2] = base + 92;
    cpu.r[8] = 4;
    title_import_adapters[TITLE_IMPORT_COPY].handler(&cpu);
    if (cpu.r[0] != base + 16 || ld32(title_image + 16) != 0xdeadbeefu) return 11;
    cpu.r[2] = base + 17;
    title_copy_import(&cpu);
    if (cpu.r[0] || ld32(title_image + 16) != 0xdeadbeefu) return 12;

    cpu.r[1] = UINT64_MAX;
    cpu.r[2] = 2;
    title_calloc_import(&cpu);
    if (cpu.r[0] || heap_in_use) return 13;
    cpu.r[1] = 4;
    title_calloc_import(&cpu);
    if (cpu.r[0] != (u64)heap_block || ld64(heap_block) || !heap_in_use) return 14;
    if (!title_access((u64)heap_block + 7, 1, 0x80000000, 0x20000000) ||
        title_access((u64)heap_block + 7, 2, 0x40000000, 0)) return 15;
    cpu.r[1] = (u64)heap_block + 1;
    title_free_import(&cpu);
    if (!heap_in_use || heap_releases) return 16;
    cpu.r[1] = (u64)heap_block;
    title_free_import(&cpu);
    title_free_import(&cpu);
    if (heap_in_use || heap_releases != 1 || title_access((u64)heap_block, 1, 0x40000000, 0)) return 17;
    cpu.r[1] = 16;
    title_malloc_import(&cpu);
    if (cpu.r[0] != (u64)heap_block || !heap_in_use) return 18;
    title_heap_clear();
    if (heap_in_use || heap_releases != 2 || title_heap_bytes) return 19;
    heap_releases = 0;

    _Alignas(16) u8 first[TITLE_TEB_BYTES], second[TITLE_TEB_BYTES];
    title_teb_initialize(first, 7, 42);
    title_teb_initialize(second, 7, 43);
    test_teb = first;
    cpu.gs_base = (u64)first;
    cpu.r[1] = 0xfedcbabe12345678ull;
    cpu.r[0] = 161;
    title_set_last_error_import(&cpu);
    if (cpu.r[0] != 161 || ld32(first + TITLE_TEB_ERROR) != 0x12345678) return 20;
    title_thread_id_import(&cpu);
    if (cpu.r[0] != 42) return 21;
    test_teb = second;
    title_set_last_error_import(&cpu); /* Reject the stale first-thread context. */
    cpu.gs_base = (u64)second;
    title_get_last_error_import(&cpu);
    if (cpu.r[0]) return 22;
    title_thread_id_import(&cpu);
    if (cpu.r[0] != 43 || ld32(first + TITLE_TEB_ERROR) != 0x12345678) return 23;
    test_teb = NULL;

    cpu.r[1] = base + 63;
    cpu.r[2] = base + 16;
    title_pc_to_file_header_import(&cpu);
    if (cpu.r[0] != base || ld64(title_image + 16) != base) return 24;
    cpu.r[1] = base + sizeof title_image;
    title_pc_to_file_header_import(&cpu);
    if (cpu.r[0] || ld64(title_image + 16)) return 25;
    cpu.r[1] = base + 63;
    cpu.r[2] = base + 17;
    title_pc_to_file_header_import(&cpu);
    if (cpu.r[0] || ld64(title_image + 16)) return 26;
    cpu.r[2] = base + 64;
    title_pc_to_file_header_import(&cpu);
    if (cpu.r[0] || ld32(title_image + 92) != 0xdeadbeefu) return 27;

    u64 list = base, first_entry = base + 16, second_entry = (u64)heap_block;
    if (title_heap_allocate(16, 1) != second_entry) return 28;
    memset(title_image, 0x5a, 32);
    cpu.r[1] = list;
    title_slist_init_import(&cpu);
    if (ld64(title_image) || ld64(title_image + 8) || title_image[16] != 0x5a) return 29;
    cpu.r[2] = first_entry;
    title_slist_push_import(&cpu);
    if (cpu.r[0] || ld64(title_image + 16) || ld64(title_image) != first_entry) return 30;
    cpu.r[2] = second_entry;
    title_slist_push_import(&cpu);
    if (cpu.r[0] != first_entry || ld64(heap_block) != first_entry ||
        ld64(title_image) != second_entry || ld64(title_image + 8) != 2) return 31;
    cpu.r[2] = base + 65;
    title_slist_push_import(&cpu);
    if (cpu.r[0] || ld64(title_image) != second_entry || ld64(title_image + 8) != 2) return 32;
    title_slist_flush_import(&cpu);
    if (cpu.r[0] != second_entry || ld64(title_image) || ld64(title_image + 8) ||
        ld64(heap_block) != first_entry) return 33;
    title_slist_flush_import(&cpu);
    if (cpu.r[0]) return 34;
    cpu.r[1] = base + 32;
    st64(title_image + 32, 123);
    title_slist_init_import(&cpu);
    if (ld64(title_image + 32) != 123) return 35;
    title_heap_clear();

    memcpy(title_image + 64, "test", 5);
    cpu.r[1] = base;
    cpu.r[2] = 5;
    cpu.r[8] = base + 64;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] || ld32(title_image) != ld32(title_image + 64) || title_image[4]) return 36;
    cpu.r[2] = 4;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] != 34 || title_image[0] || title_image[1] != 'e') return 37;
    cpu.r[8] = 0;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] != 22 || title_image[0]) return 38;
    cpu.r[1] = base + 64;
    cpu.r[8] = base;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] != 22 || ld32(title_image + 64) != 0x74736574u || title_image[68]) return 39;
    cpu.r[1] = base + 31;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] != 22 || title_image[31] != 0x5a) return 40;
    cpu.r[1] = base + 1;
    cpu.r[2] = 5;
    cpu.r[8] = base + 1;
    title_strcpy_s_import(&cpu);
    if (cpu.r[0] != 22 || title_image[1] != 'e') return 41;

    cpu.r[1] = base;
    st64(title_image, 0);
    st64(title_image + 8, 0);
    st64(title_image + 16, 123);
    title_onexit_init_import(&cpu);
    if (cpu.r[0] || ld64(title_image + 16)) return 42;
    st64(title_image, base + 24);
    st64(title_image + 16, base + 32);
    title_onexit_init_import(&cpu);
    if (cpu.r[0] || ld64(title_image) != base + 24 || ld64(title_image + 16) != base + 32) return 43;
    cpu.r[1] = base + 16;
    title_onexit_init_import(&cpu);
    if (cpu.r[0] != UINT32_MAX || ld64(title_image + 16) != base + 32) return 44;

    test_teb = first;
    cpu.gs_base = (u64)first;
    memcpy(title_image + 64, "tEsT", 5);
    cpu.r[1] = base + 64;
    title_module_handle_a_import(&cpu);
    if (cpu.r[0] != base || ld32(first + TITLE_TEB_ERROR) != 0x12345678) return 45;
    const u8 wide[] = {'T', 0, 'e', 0, 's', 0, 't', 0, 0, 0};
    memcpy(title_image + 64, wide, sizeof wide);
    title_module_handle_w_import(&cpu);
    if (cpu.r[0] != base) return 46;
    cpu.r[1] = base + 95;
    title_module_handle_w_import(&cpu);
    if (cpu.r[0] || ld32(first + TITLE_TEB_ERROR) != 126) return 47;
    cpu.r[1] = base;
    cpu.r[2] = base + 64;
    memcpy(title_image + 64, "Ab", 3);
    title_proc_address_import(&cpu);
    if (cpu.r[0] != base + 32) return 48;
    cpu.r[2] = 8;
    title_proc_address_import(&cpu);
    if (cpu.r[0] != base + 64) return 49;
    cpu.r[2] = 9;
    title_proc_address_import(&cpu);
    if (cpu.r[0] || ld32(first + TITLE_TEB_ERROR) != 127) return 50;
    cpu.r[2] = base;
    cpu.r[8] = 16;
    title_module_filename_import(&cpu);
    if (cpu.r[0] != 11 || ld32(title_image) != 0x003a0047 || ld32(title_image + 20) != 'l' ||
        ld32(first + TITLE_TEB_ERROR)) return 51;
    cpu.r[8] = 3;
    title_module_filename_import(&cpu);
    if (cpu.r[0] != 3 || title_image[4] || title_image[5] ||
        ld32(first + TITLE_TEB_ERROR) != 122) return 52;
    st32(title_image + 64, 32);
    st32(title_image + 68, 64);
    st32(title_image + 72, 76);
    cpu.r[1] = base + 63;
    cpu.r[2] = base;
    title_lookup_function_import(&cpu);
    if (cpu.r[0] != base + 64 || ld64(title_image) != base) return 54;
    cpu.r[1] = base + 64;
    title_lookup_function_import(&cpu);
    if (cpu.r[0] || ld64(title_image)) return 55;
    cpu.r[1] = base + 32;
    cpu.r[2] = base + 64;
    title_lookup_function_import(&cpu);
    if (cpu.r[0] || ld32(title_image + 64) != 32) return 56;
    cpu.r[1] = 0x1234567800000028ull;
    title_processor_feature_import(&cpu);
    if (cpu.r[0] != 1) return 57;
    cpu.r[1] = 41;
    title_processor_feature_import(&cpu);
    if (cpu.r[0]) return 58;
    test_initializer_calls = test_initializer_trace = 0;
    st64(title_image + 64, base + 32);
    st64(title_image + 72, 0);
    st64(title_image + 80, base + 40);
    st64(title_image + 88, base + 48);
    cpu.r[1] = base + 64;
    cpu.r[2] = base + 96;
    title_initterm_e_import(&cpu);
    if (cpu.r[0] != 19 || test_initializer_calls != 2 || test_initializer_trace != 12) return 59;
    test_initializer_calls = test_initializer_trace = 0;
    title_initterm_import(&cpu);
    if (cpu.r[0] != 19 || test_initializer_calls != 3 || test_initializer_trace != 123) return 60;
    test_initializer_calls = test_initializer_trace = 0;
    st64(title_image + 88, base + 64);
    title_initterm_e_import(&cpu);
    if (cpu.r[0] != UINT32_MAX || test_initializer_calls) return 61;
    cpu.r[2] = cpu.r[1];
    title_initterm_e_import(&cpu);
    if (cpu.r[0] || test_initializer_calls) return 62;
    cpu.r[2] = cpu.r[1] - 8;
    title_initterm_e_import(&cpu);
    if (cpu.r[0] != UINT32_MAX || test_initializer_calls) return 63;
    test_module_references = 0;
    cpu.r[1] = base + 64;
    memcpy(title_image + 64, "tEsT", 5);
    title_load_library_a_import(&cpu);
    if (cpu.r[0] != base || test_module_references != 1) return 64;
    memcpy(title_image + 64, wide, sizeof wide);
    cpu.r[2] = 0;
    cpu.r[8] = 0;
    title_load_library_ex_w_import(&cpu);
    if (cpu.r[0] != base || test_module_references != 2) return 65;
    cpu.r[8] = 2;
    title_load_library_ex_w_import(&cpu);
    if (cpu.r[0] || test_module_references != 2 || ld32(first + TITLE_TEB_ERROR) != 50) return 66;
    cpu.r[1] = base;
    title_free_library_import(&cpu);
    if (cpu.r[0] != 1 || test_module_references != 1) return 82;
    title_free_library_import(&cpu);
    if (cpu.r[0] != 1 || test_module_references) return 83;
    title_free_library_import(&cpu);
    if (cpu.r[0] || ld32(first + TITLE_TEB_ERROR) != 6) return 84;
    cpu.r[1] = 4;
    cpu.r[2] = base + 32;
    cpu.r[8] = base;
    title_module_handle_ex_w_import(&cpu);
    if (cpu.r[0] != 1 || ld64(title_image) != base || test_module_references != 1) return 85;
    cpu.r[1] = 2;
    cpu.r[2] = base + 64;
    title_module_handle_ex_w_import(&cpu);
    if (cpu.r[0] != 1 || ld64(title_image) != base || test_module_references != 1) return 86;
    cpu.r[1] = 4;
    cpu.r[2] = base + sizeof title_image;
    title_module_handle_ex_w_import(&cpu);
    if (cpu.r[0] || ld64(title_image) || ld32(first + TITLE_TEB_ERROR) != 126) return 87;
    test_module_references = UINT32_MAX;
    cpu.r[1] = base + 64;
    cpu.r[2] = cpu.r[8] = 0;
    cpu.r[8] = 0;
    title_load_library_ex_w_import(&cpu);
    if (cpu.r[0] || test_module_references != UINT32_MAX || ld32(first + TITLE_TEB_ERROR) != 8) return 67;

    title_fls_reset();
    test_fls_callback_total = 0;
    cpu.r[1] = base + 32;
    title_fls_alloc_import(&cpu);
    if (cpu.r[0]) return 68;
    cpu.r[1] = 0;
    cpu.r[2] = 17;
    title_fls_set_import(&cpu);
    if (cpu.r[0] != 1) return 69;
    test_teb = second;
    cpu.gs_base = (u64)second;
    title_fls_get_import(&cpu);
    if (cpu.r[0] || ld32(second + TITLE_TEB_ERROR)) return 70;
    cpu.r[2] = 24;
    title_fls_set_import(&cpu);
    if (cpu.r[0] != 1) return 71;
    title_fls_get_import(&cpu);
    if (cpu.r[0] != 24) return 72;
    title_fls_free_import(&cpu);
    if (cpu.r[0] != 1 || test_fls_callback_total != 41) return 73;
    title_fls_get_import(&cpu);
    if (cpu.r[0] || ld32(second + TITLE_TEB_ERROR) != 87) return 74;
    for (unsigned i = 0; i < TITLE_FLS_SLOTS; ++i) {
        title_fls_alloc_import(&cpu);
        if (cpu.r[0] != i) return 75;
    }
    title_fls_alloc_import(&cpu);
    if (cpu.r[0] != UINT32_MAX) return 76;
    test_teb = first;
    cpu.gs_base = (u64)first;
    title_fls_get_import(&cpu);
    if (cpu.r[0] || ld32(first + TITLE_TEB_ERROR)) return 77;
    title_fls_reset();
    u64 callbacks = title_heap_allocate(24, 1);
    if (!callbacks) return 78;
    st64((u8 *)callbacks, base + 32);
    st64((u8 *)callbacks + 16, base + 48);
    st64(title_image, callbacks);
    st64(title_image + 8, callbacks + 24);
    st64(title_image + 16, callbacks + 24);
    cpu.r[1] = base;
    test_initializer_calls = test_initializer_trace = 0;
    title_execute_onexit_import(&cpu);
    if (cpu.r[0] || test_initializer_trace != 31 || test_initializer_calls != 2 ||
        ld64(title_image) || ld64(title_image + 8) || ld64(title_image + 16) || title_heap_bytes) return 79;
    title_execute_onexit_import(&cpu);
    if (cpu.r[0] || test_initializer_calls != 2) return 80;
    st64(title_image, base + 64);
    st64(title_image + 8, base + 72);
    st64(title_image + 16, base + 72);
    title_execute_onexit_import(&cpu);
    if (cpu.r[0] != UINT32_MAX || test_initializer_calls != 2 || ld64(title_image) != base + 64) return 81;
    test_image = NULL;
    cpu.r[1] = base;
    cpu.r[2] = 7;
    title_proc_address_import(&cpu);
    if (cpu.r[0] || ld32(first + TITLE_TEB_ERROR) != 6) return 53;
    test_teb = NULL;
    return 0;
}
