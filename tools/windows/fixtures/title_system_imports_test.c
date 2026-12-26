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

static u64 title_monotonic_ns(void) { return test_counter; }
static u64 title_realtime_ns(void) { return test_realtime; }
static u32 title_process_id(void) { return test_pid; }
static u8 *test_teb;
static u8 *title_active_teb(const Cpu *cpu) {
    return cpu->gs_base == (u64)test_teb ? test_teb : NULL;
}
static u64 title_registered_pc_base(u64 pc) {
    return test_image && pc - (u64)test_image < sizeof title_image ? (u64)test_image : 0;
}
static _Alignas(16) u8 heap_block[64];
static unsigned heap_in_use, heap_releases;
static void *title_host_allocate(u32 bytes) {
    if (heap_in_use || bytes > sizeof heap_block) return NULL;
    heap_in_use = 1;
    memset(heap_block, 0xab, sizeof heap_block);
    return heap_block;
}
static void title_host_release(void *pointer) {
    if (pointer != heap_block || !heap_in_use) __builtin_trap();
    heap_in_use = 0;
    ++heap_releases;
}
void rt_trap(const char *reason) { (void)reason; __builtin_trap(); }

static int title_guest_range(u64 address, u32 width, u32 required, u32 forbidden) {
    if (!*rt_unit.img || address < (u64)*rt_unit.img) return 0;
    u64 rva = address - (u64)*rt_unit.img;
    /* [0,32) is writable, [32,64) is executable, [64,96) is read-only. */
    if (rva >= sizeof title_image || width > 32 - rva % 32) return 0;
    u32 flags = rva < 32 ? 0xc0000000 : rva < 64 ? 0x60000000 : 0x40000000;
    return (flags & required) == required && !(flags & forbidden);
}

#include "title_system_imports.h"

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
    return 0;
}
