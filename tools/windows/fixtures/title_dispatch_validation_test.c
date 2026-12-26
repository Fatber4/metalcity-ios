#include "rt.h"
#include "title_dispatch_validation.h"

static void dummy(Cpu *cpu) { (void)cpu; }
static int code(const void *context, u32 rva) { (void)context; return rva >= 0x1000 && rva < 0x2000; }

__declspec(dllexport) unsigned title_dispatch_validation_test(void) {
    RtEntry entries[63];
    u32 functions[60];
    u8 *image = NULL;
    unsigned n = 63;
    RtUnit unit = {&image, entries, &n};
    for (unsigned i = 0; i < 63; ++i) {
        entries[i] = (RtEntry){0x1000 + i * 4, dummy, i == 5 || i == 9};
    }
    unsigned j = 0;
    for (unsigned i = 0; i < 63 && j < 60; ++i)
        if (i != 5 && i != 7 && i != 9) functions[j++] = entries[i].rva;
    if (!title_dispatch_valid(&unit, functions, 60, code, NULL)) return 1;
    functions[0] = entries[5].rva;
    if (title_dispatch_valid(&unit, functions, 60, code, NULL)) return 2;
    functions[0] = entries[0].rva;
    entries[7].rva = 0x0fff;
    if (title_dispatch_valid(&unit, functions, 60, code, NULL)) return 3;
    entries[7].rva = 0x1000 + 7 * 4;
    entries[7].fn = NULL;
    if (title_dispatch_valid(&unit, functions, 60, code, NULL)) return 4;
    entries[7].fn = dummy;
    entries[7].pad = 2;
    if (title_dispatch_valid(&unit, functions, 60, code, NULL)) return 5;
    entries[7].pad = 0;
    n = 59;
    if (title_dispatch_valid(&unit, functions, 60, code, NULL)) return 6;
    return 0;
}
