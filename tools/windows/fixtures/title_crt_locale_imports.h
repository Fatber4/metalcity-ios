/* Bounded C-locale adapters. Use the pinned ucrt/convert.rs size-query
 * contract and Windows UCRT's C-locale single-byte encoding. */
static void title_locale_convert(Cpu *cpu, unsigned input_width) {
    u64 dst = cpu->r[1], src = cpu->r[2], maximum = dst ? cpu->r[8] : UINT64_MAX;
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = UINT64_MAX;
    if (!thread) return;
    unsigned output_width = 3 - input_width;
    if (!src || (input_width == 2 && src % 2) || (dst && dst % output_width)) {
        const u64 arguments[5] = {0};
        title_invalid_parameter_error(cpu, arguments, 0, 22);
        return;
    }

    u32 count = 0;
    for (; count < maximum; ++count) {
        u64 offset = (u64)count * output_width;
        if (count >= TITLE_STRING_LIMIT) {
            thread->crtErrno = 34;
            return;
        }
        u64 input_offset = (u64)count * input_width;
        if (input_offset > UINT64_MAX - src || !title_access(src + input_offset, input_width, 0x40000000u, 0)) {
            thread->crtErrno = 22;
            return;
        }
        const u8 *input = (const u8 *)(src + input_offset);
        u32 value = input_width == 1 ? *input : ld16(input);
        if (value > UINT8_MAX) {
            thread->crtErrno = 42;
            return;
        }
        if (dst) {
            u8 *output = offset <= UINT64_MAX - dst ?
                title_guest_output(dst + offset, output_width, output_width) : NULL;
            if (!output) {
                thread->crtErrno = 22;
                return;
            }
            if (output_width == 1) *output = (u8)value;
            else st16(output, value);
        }
        if (!value) break;
    }
    cpu->r[0] = count;
}

static void title_wcstombs_import(Cpu *cpu) { title_locale_convert(cpu, 2); }
static void title_mbstowcs_import(Cpu *cpu) { title_locale_convert(cpu, 1); }
static void title_btowc_import(Cpu *cpu) {
    cpu->r[0] = (u32)cpu->r[1] == UINT32_MAX ? UINT16_MAX : (u8)cpu->r[1];
}
static void title_wctob_import(Cpu *cpu) {
    u16 value = (u16)cpu->r[1];
    cpu->r[0] = value <= UINT8_MAX ? (u32)(int8_t)value : UINT32_MAX;
}

/* Preserve the upstream ucrt/string.rs message lookup. The buffer belongs
 * to the guest thread and is reusable, so calls do not leak guest memory. */
static const char *title_crt_message(int32_t error) {
    static const char *const common[] = {
        "No error", "Operation not permitted", "No such file or directory", "No such process",
        "Interrupted function call", "Input/output error", "No such device or address", "Arg list too long",
        "Exec format error", "Bad file descriptor", "No child processes", "Resource temporarily unavailable",
        "Not enough space", "Permission denied", "Bad address", NULL, "Resource device", "File exists",
        "Improper link", "No such device", "Not a directory", "Is a directory", "Invalid argument",
        "Too many open files in system", "Too many open files", "Inappropriate I/O control operation", NULL,
        "File too large", "No space left on device", "Invalid seek", "Read-only file system", "Too many links",
        "Broken pipe", "Domain error", "Result too large", NULL, "Resource deadlock avoided", NULL,
        "Filename too long", "No locks available", "Function not implemented", "Directory not empty",
        "Illegal byte sequence",
    };
    static const char *const extended[] = {
        "address in use", "address not available", "address family not supported",
        "connection already in progress", "bad message", "operation canceled", "connection aborted",
        "connection refused", "connection reset", "destination address required", "host unreachable",
        "identifier removed", "operation in progress", "already connected", "too many symbolic link levels",
        "message size", "network down", "network reset", "network unreachable", "no buffer space",
        "no message available", "no link", "no message", "no protocol option", "no stream resources",
        "not a stream", "not connected", "state not recoverable", "not a socket", "not supported",
        "operation not supported", NULL, "value too large", "owner dead", "protocol error",
        "protocol not supported", "wrong protocol type", "stream timeout", "timed out",
        "text file busy", "operation would block",
    };
    const char *text = NULL;
    if ((u32)error < sizeof common / sizeof *common) text = common[error];
    else if (error >= 100 && (u32)(error - 100) < sizeof extended / sizeof *extended) text = extended[error - 100];
    return text ? text : "Unknown error";
}

static void title_strerror_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = 0;
    if (!thread) return;
    const char *text = title_crt_message((int32_t)cpu->r[1]);
    size_t bytes = strlen(text) + 1;
    if (bytes > sizeof thread->crtMessage) return;
    memcpy(thread->crtMessage, text, bytes);
    cpu->r[0] = (u64)thread->crtMessage;
}
