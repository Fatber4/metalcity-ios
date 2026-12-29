/* The macro is enabled by paired inspection builds linking the checked Rust
 * helpers. The caller must own the guest memory for the whole call. */
#include "title_win64_varargs.h"

enum { TITLE_FORMAT_MAX_UNITS = 16384 };
typedef struct { u32 written; int32_t result; u32 error; } TitleFormatResult;
extern void metalcity_buffer_format(u64, u64, u64, u64, u64, u64, u32, u32, u16 *,
                                     TitleFormatResult *, int (*)(u64, u8 *, u32));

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

static void title_buffer_format_import(Cpu *cpu, unsigned wide, unsigned mode, int explicit_max) {
    if (!title_active_crt_context(cpu)) {
        cpu->r[0] = UINT32_MAX;
        return;
    }
    u64 address = cpu->r[2], capacity = cpu->r[8], format = cpu->r[9], slots, locale;
    u64 maximum = UINT64_MAX - 1;
    unsigned next = 4;
    int valid = 1;
    if (explicit_max) {
        maximum = format;
        valid = title_win64_stack_argument(cpu, next++, title_stack_low(), title_stack_high(), &format);
    }
    unsigned width = wide ? 2 : 1;
    u8 *destination = NULL;
    if (capacity && capacity <= UINT32_MAX / width)
        destination = title_guest_output(address, (u32)capacity * width, width);
    int allowed = capacity ? destination != NULL : mode == 0 || (!address && maximum == 0);
    TitleFormatResult result = {0, -1, 22};
    u16 output[TITLE_FORMAT_MAX_UNITS + 1];
    if (allowed && valid &&
        title_win64_stack_argument(cpu, next, title_stack_low(), title_stack_high(), &locale) &&
        title_win64_stack_argument(cpu, next + 1, title_stack_low(), title_stack_high(), &slots)) {
        metalcity_buffer_format(cpu->r[1], format, locale, slots, capacity, maximum,
                                mode, wide, output, &result, title_format_read);
        if (!mode && address && !capacity && !result.error && (cpu->r[1] & 3u) != 2u)
            result.result = -1;
    }
    if (destination) {
        for (u32 i = 0; i < result.written; ++i) {
            if (wide) st16(destination + 2 * i, output[i]);
            else destination[i] = (u8)output[i];
        }
        if (result.error && mode == 1) {
            if (wide) st16(destination, 0);
            else destination[0] = 0;
        }
    }
    cpu->r[0] = (u32)result.result;
    if (result.error) {
        const u64 arguments[5] = {0};
        title_invalid_parameter_error(cpu, arguments, 0, result.error);
    }
}

static void title_vsprintf_import(Cpu *cpu) { title_buffer_format_import(cpu, 0, 0, 0); }
static void title_vswprintf_import(Cpu *cpu) { title_buffer_format_import(cpu, 1, 0, 0); }
static void title_vswprintf_s_import(Cpu *cpu) { title_buffer_format_import(cpu, 1, 1, 0); }
static void title_vsnprintf_s_import(Cpu *cpu) { title_buffer_format_import(cpu, 0, 1, 1); }
static void title_vsnwprintf_s_import(Cpu *cpu) { title_buffer_format_import(cpu, 1, 1, 1); }

static void title_vfprintf_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[2], TITLE_FILE_STREAM);
    cpu->r[0] = UINT32_MAX;
    if (!file) return;
    if (!file->writable) {
        title_stream_errno(cpu, file, 9);
        return;
    }
    u64 slots;
    TitleFormatResult result = {0, -1, 22};
    u16 output[TITLE_FORMAT_MAX_UNITS + 1];
    if (title_win64_stack_argument(cpu, 4, title_stack_low(), title_stack_high(), &slots))
        metalcity_buffer_format(cpu->r[1], cpu->r[8], cpu->r[9], slots, 0, 0, 2, 0,
                                output, &result, title_format_read);
    if (result.error) {
        const u64 arguments[5] = {0};
        title_invalid_parameter_error(cpu, arguments, 0, result.error);
        return;
    }
    u8 *bytes = (u8 *)output;
    for (u32 i = 0; i < result.written; ++i) bytes[i] = (u8)output[i];
    if (title_crt_write(cpu, file, bytes, result.written) == result.written)
        cpu->r[0] = (u32)result.result;
}
