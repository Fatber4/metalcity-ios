/* Bounded adaptation of BareMetalVI-iOS ucrt/string.rs secure copy and
 * append helpers. Validate the entire source prefix before changing output. */
static void title_secure_string(Cpu *cpu, unsigned width, int append, u64 maximum) {
    u64 address = cpu->r[1], capacity = cpu->r[2], source = cpu->r[8];
    if (!title_active_crt_context(cpu)) { cpu->r[0] = 22; return; }
    if (!append && !maximum && !address && !capacity) { cpu->r[0] = 0; return; }
    u8 *out = capacity && capacity <= TITLE_STRING_LIMIT ?
        title_guest_output(address, (u32)capacity * width, width) : NULL;
    u32 error = 22;
    if (!out || (maximum && !source)) goto fail;
    u32 start = 0;
    if (append) {
        if (!title_access(address, (u32)capacity * width, 0x40000000u, 0)) goto fail;
        while (start < capacity && (width == 1 ? out[start] : ld16(out + 2 * start))) ++start;
        if (start == capacity) goto fail;
    }

    u32 available = (u32)capacity - start - 1;
    u32 copied = 0;
    int exhausted = 0;
    // SIZE_MAX requests truncation only on count-taking copy entry points.
    while (copied < maximum) {
        u64 offset = (u64)copied * width;
        if (offset > UINT64_MAX - source ||
            !title_access(source + offset, width, 0x40000000u, 0)) goto fail;
        const u8 *next = (const u8 *)(source + offset);
        if (!(width == 1 ? *next : ld16(next))) break;
        if (copied == available) {
            if (maximum != UINT64_MAX) { error = 34; goto fail; }
            exhausted = 1;
            break;
        }
        ++copied;
    }
    if (copied && source < address + (start + copied + 1ull) * width &&
        address < source + (u64)copied * width) goto fail;
    if (copied) memcpy(out + start * width, (const void *)source, copied * width);
    memset(out + (start + copied) * width, 0, width);
    cpu->r[0] = exhausted ? 80 : 0;
    return;

fail:
    if (out) memset(out, 0, width);
    cpu->r[0] = error;
    const u64 arguments[5] = {0};
    title_invalid_parameter_error(cpu, arguments, 0, error);
}

static void title_wcs_cpy_s_import(Cpu *cpu) { title_secure_string(cpu, 2, 0, UINT64_MAX - 1); }
static void title_wcs_cat_s_import(Cpu *cpu) { title_secure_string(cpu, 2, 1, UINT64_MAX - 1); }
static void title_str_cat_s_import(Cpu *cpu) { title_secure_string(cpu, 1, 1, UINT64_MAX - 1); }
static void title_strn_cpy_s_import(Cpu *cpu) { title_secure_string(cpu, 1, 0, cpu->r[9]); }

/* Preserve the caller-owned scan cursor used by BareMetalVI-iOS wcstok_s
 * and strtok_s. Character classification is by code unit. */
static int title_token_unit(u64 address, unsigned width, u32 *unit) {
    if (!title_access(address, width, 0x40000000u, 0)) return 0;
    const u8 *ptr = (const u8 *)address;
    *unit = width == 1 ? *ptr : ld16(ptr);
    return 1;
}

static int title_is_delimiter(u32 unit, const u32 *delimiters, unsigned count) {
    for (unsigned i = 0; i < count; ++i)
        if (unit == delimiters[i]) return 1;
    return 0;
}

static void title_tokenize(Cpu *cpu, unsigned width) {
    u64 text = cpu->r[1], sep = cpu->r[2], cursor = cpu->r[8];
    cpu->r[0] = 0;
    if (!title_active_crt_context(cpu)) return;
    u8 *context = title_guest_output(cursor, 8, 8);
    if (!context || !sep || (!text && !title_access(cursor, 8, 0x40000000u, 0))) goto fail;
    u64 start = text ? text : ld64(context);
    if (!start) goto fail;
    u32 delimiters[256];
    unsigned count = 0;
    for (; count < sizeof delimiters / sizeof *delimiters; ++count) {
        u64 address = sep + (u64)count * width;
        if (address < sep || !title_token_unit(address, width, &delimiters[count])) goto fail;
        if (!delimiters[count]) break;
    }
    if (count == sizeof delimiters / sizeof *delimiters) goto fail;
    u64 token = 0;
    for (unsigned i = 0; i < TITLE_STRING_LIMIT; ++i) {
        u64 address = start + (u64)i * width;
        u32 unit;
        if (address < start || !title_token_unit(address, width, &unit) ||
            (address < cursor + 8 && cursor < address + width)) goto fail;
        int separator = title_is_delimiter(unit, delimiters, count);
        if (!unit || (token && separator)) {
            if (separator && unit) {
                u8 *split = title_guest_output(address, width, width);
                if (!split) goto fail;
                memset(split, 0, width);
            }
            st64(context, address + (unit ? width : 0));
            cpu->r[0] = token;
            return;
        }
        if (!token && !separator) token = address;
    }
fail:
    {
        const u64 arguments[5] = {0};
        title_invalid_parameter_error(cpu, arguments, 0, 22);
    }
}

static void title_wcstok_s_import(Cpu *cpu) { title_tokenize(cpu, 2); }
static void title_strtok_s_import(Cpu *cpu) { title_tokenize(cpu, 1); }
