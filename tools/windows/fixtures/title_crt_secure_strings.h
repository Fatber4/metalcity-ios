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
