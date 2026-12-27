/* The macro is enabled by paired inspection builds linking the checked Rust
 * helpers. The caller must own the guest memory for the whole call. */
#include "title_win64_varargs.h"

extern int32_t metalcity_secure_format(u64, u64, u64, u64, u8 *, u32,
                                     int (*)(u64, u8 *, u32));

static int title_format_read(u64 address, u8 *output, u32 bytes) {
    if (!title_access(address, bytes, 0x40000000, 0x20000000)) return 0;
    memcpy(output, (const void *)address, bytes);
    return 1;
}

static void title_secure_format_import(Cpu *cpu) {
    enum { FORMAT_BUFFER_BYTES = 16385 };
    TitleThreadContext *thread = title_active_crt_context(cpu);
    u64 address = cpu->r[2], capacity = cpu->r[8], locale, slots;
    cpu->r[0] = UINT32_MAX;
    if (!thread) return;
    if (!capacity || capacity > UINT32_MAX ||
        !title_guest_output(address, (u32)capacity, 1)) {
        thread->crtErrno = 22;
        return;
    }
    u8 output[FORMAT_BUFFER_BYTES];
    int32_t result = -22;
    if (title_win64_stack_argument(cpu, 4, title_stack_low(), title_stack_high(), &locale) &&
        title_win64_stack_argument(cpu, 5, title_stack_low(), title_stack_high(), &slots)) {
        u32 limit = capacity < sizeof output ? (u32)capacity : sizeof output;
        result = metalcity_secure_format(cpu->r[1], cpu->r[9], locale, slots,
                                        output, limit, title_format_read);
    }
    if (result < 0) {
        *(u8 *)address = 0;
        thread->crtErrno = (u32)-result;
        return;
    }
    memcpy((void *)address, output, (u32)result + 1);
    cpu->r[0] = (u32)result;
}
