/* BareMetalVI-iOS ucrt/convert.rs parse_int, with checked guest reads,
 * Windows integer widths and this runtime's per-thread errno. */
static int title_integer_digit(u32 character) {
    if (character >= '0' && character <= '9') return character - '0';
    character |= 0x20;
    if (character >= 'a' && character <= 'z') return character - 'a' + 10;
    return -1;
}

static int title_integer_unit(u64 start, unsigned width, unsigned index, u32 *unit) {
    u64 offset = (u64)width * index;
    return index < TITLE_STRING_LIMIT && offset <= UINT64_MAX - start &&
           title_token_unit(start + offset, width, unit);
}

static void title_parse_integer(Cpu *cpu, unsigned width, unsigned bits, int is_signed, int decimal) {
    u64 start = cpu->r[1], end_address = decimal ? 0 : cpu->r[2];
    int base = decimal ? 10 : (int32_t)cpu->r[8];
    cpu->r[0] = 0;
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (!thread) return;
    u8 *end = end_address ? title_guest_output(end_address, 8, 8) : NULL;
    if (!start || (end_address && !end) || base < 0 || base == 1 || base > 36) goto invalid;

    unsigned index = 0;
    u32 character;
    do {
        if (!title_integer_unit(start, width, index++, &character)) goto invalid;
    } while (character == ' ' || (character >= '\t' && character <= '\r'));
    int negative = character == '-';
    if ((negative || character == '+') && !title_integer_unit(start, width, index++, &character)) goto invalid;
    if ((base == 0 || base == 16) && character == '0') {
        u32 marker;
        if (!title_integer_unit(start, width, index, &marker)) goto invalid;
        if (marker == 'x' || marker == 'X') {
            /* UCRT reports no conversion for a prefix without a hex digit. */
            if (!title_integer_unit(start, width, index + 1, &character)) goto invalid;
            base = 16;
            index += 2;
        }
    }
    if (!base) base = character == '0' ? 8 : 10;
    u64 mask = bits == 32 ? UINT32_MAX : UINT64_MAX;
    u64 limit = is_signed ? (mask >> 1) + negative : mask;
    u64 value = 0;
    int any = 0, overflow = 0, digit;
    while ((digit = title_integer_digit(character)) >= 0 && digit < base) {
        any = 1;
        if (value > (limit - (u64)digit) / (u32)base) overflow = 1;
        else if (!overflow) value = value * (u32)base + (u32)digit;
        if (!title_integer_unit(start, width, index++, &character)) goto invalid;
    }
    if (end) st64(end, any ? start + (u64)(index - 1) * width : start);
    if (overflow) {
        thread->crtErrno = 34;
        value = limit;
        if (!is_signed) negative = 0;
    }
    cpu->r[0] = (negative ? 0 - value : value) & mask;
    return;

invalid:
    if (end) st64(end, start);
    const u64 arguments[5] = {0};
    title_invalid_parameter_error(cpu, arguments, 0, 22);
}

static void title_strtol_import(Cpu *cpu) { title_parse_integer(cpu, 1, 32, 1, 0); }
static void title_strtoul_import(Cpu *cpu) { title_parse_integer(cpu, 1, 32, 0, 0); }
static void title_strtoll_import(Cpu *cpu) { title_parse_integer(cpu, 1, 64, 1, 0); }
static void title_strtoull_import(Cpu *cpu) { title_parse_integer(cpu, 1, 64, 0, 0); }
static void title_wcstoull_import(Cpu *cpu) { title_parse_integer(cpu, 2, 64, 0, 0); }
static void title_atoi_import(Cpu *cpu) { title_parse_integer(cpu, 1, 32, 1, 1); }
static void title_atoll_import(Cpu *cpu) { title_parse_integer(cpu, 1, 64, 1, 1); }
static void title_wtoi_import(Cpu *cpu) { title_parse_integer(cpu, 2, 32, 1, 1); }
