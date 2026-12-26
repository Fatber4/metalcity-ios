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
    return 0;
}
