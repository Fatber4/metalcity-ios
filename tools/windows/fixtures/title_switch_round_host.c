#include "rt.h"

extern const RtUnit rt_unit;

void rt_trap(const char *reason) {
    (void)reason;
    __builtin_trap();
}

void rt_dispatch(Cpu *cpu, u64 address) {
    (void)cpu;
    (void)address;
    rt_trap("unresolved fixture dispatch");
}

static void run(u32 rva, const void *image, Cpu *cpu, u64 *stack) {
    *rt_unit.img = (u8 *)image;
    cpu->r[4] = (u64)(stack + 7);
    for (unsigned i = 0; i < *rt_unit.n; ++i) {
        if (rt_unit.tab[i].rva == rva && !rt_unit.tab[i].pad) {
            rt_unit.tab[i].fn(cpu);
            return;
        }
    }
    rt_trap("missing fixture export");
}

__declspec(dllexport) u32 switch_lifted(const void *image, u32 index) {
    Cpu cpu = {0};
    u64 stack[8] = {0};
    cpu.r[1] = index;
    run(SWITCH_RVA, image, &cpu, stack);
    return (u32)cpu.r[0];
}

__declspec(dllexport) void round_lifted(const void *image, const void *input, void *output) {
    Cpu cpu = {0};
    u64 stack[8] = {0};
    cpu.r[1] = (u64)input;
    cpu.r[2] = (u64)output;
    run(ROUND_RVA, image, &cpu, stack);
}
