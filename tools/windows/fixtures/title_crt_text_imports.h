/* Bounded C-locale adapters following the pinned UCRT string operations.
 * The host never dereferences a string supplied by the guest directly. */
static u32 title_text_read(u64 base, u32 index, u32 width) {
    u64 offset = (u64)index * width;
    if (index >= TITLE_STRING_LIMIT || offset > UINT64_MAX - base ||
        !title_access(base + offset, width, 0x40000000u, 0)) {
        rt_trap("CRT string read leaves the guest region or diagnostic limit");
        return 0;
    }
    const u8 *address = (const u8 *)(base + offset);
    return width == 1 ? ld8(address) : ld16(address);
}

static u32 title_text_length(u64 address, u64 maximum, u32 width) {
    u32 count = 0;
    while (count < maximum && title_text_read(address, count, width)) ++count;
    return count;
}

static void title_strlen_import(Cpu *cpu) {
    cpu->r[0] = title_text_length(cpu->r[1], UINT64_MAX, 1);
}

static void title_strncnt_import(Cpu *cpu) {
    cpu->r[0] = title_text_length(cpu->r[1], cpu->r[2], 1);
}

static void title_wcslen_import(Cpu *cpu) {
    cpu->r[0] = title_text_length(cpu->r[1], UINT64_MAX, 2);
}

static void title_wcsnlen_import(Cpu *cpu) {
    cpu->r[0] = title_text_length(cpu->r[1], cpu->r[2], 2);
}

static int title_ascii_lower(int value) {
    return value >= 'A' && value <= 'Z' ? value + ('a' - 'A') : value;
}

static int title_ascii_upper(int value) {
    return value >= 'a' && value <= 'z' ? value - ('a' - 'A') : value;
}

static int title_text_compare(u64 left, u64 right, u64 maximum, u32 width, int fold) {
    for (u32 i = 0; i < maximum; ++i) {
        u32 a = title_text_read(left, i, width), b = title_text_read(right, i, width);
        if (fold) {
            a = (u32)title_ascii_lower((int)a);
            b = (u32)title_ascii_lower((int)b);
        }
        if (a != b) return a < b ? -1 : 1;
        if (!a) break;
    }
    return 0;
}

static void title_strcmp_import(Cpu *cpu) {
    cpu->r[0] = (u32)title_text_compare(cpu->r[1], cpu->r[2], UINT64_MAX, 1, 0);
}

static void title_stricmp_import(Cpu *cpu) {
    cpu->r[0] = (u32)title_text_compare(cpu->r[1], cpu->r[2], UINT64_MAX, 1, 1);
}

static void title_strnicmp_import(Cpu *cpu) {
    cpu->r[0] = (u32)title_text_compare(cpu->r[1], cpu->r[2], cpu->r[8], 1, 1);
}

static void title_wcscmp_import(Cpu *cpu) {
    cpu->r[0] = (u32)title_text_compare(cpu->r[1], cpu->r[2], UINT64_MAX, 2, 0);
}

static void title_strcspn_import(Cpu *cpu) {
    u8 reject[256] = {0};
    for (u32 i = 0, c; (c = title_text_read(cpu->r[2], i, 1)); ++i) reject[c] = 1;
    u32 i = 0;
    for (u32 c; (c = title_text_read(cpu->r[1], i, 1)) && !reject[c]; ++i) {}
    cpu->r[0] = i;
}

static void title_wcsdup_import(Cpu *cpu) {
    u64 source = cpu->r[1];
    u32 count = title_text_length(source, UINT64_MAX, 2);
    cpu->r[0] = title_heap_allocate(2ull * (count + 1), 0);
    if (cpu->r[0]) {
        u8 *copy = (u8 *)cpu->r[0];
        for (u32 i = 0; i <= count; ++i) st16(copy + 2 * i, title_text_read(source, i, 2));
    }
}

/* Numeric masks match the UCRT C-locale character classes. */
static u32 title_ascii_mask(u32 c) {
    u32 flags = 0;
    if (c >= 'A' && c <= 'Z') flags |= 1 | 0x100;
    if (c >= 'a' && c <= 'z') flags |= 2 | 0x100;
    if (c >= '0' && c <= '9') flags |= 4 | 0x80;
    if (c == ' ' || (c >= 9 && c <= 13)) flags |= 8;
    if ((c >= 'A' && c <= 'F') || (c >= 'a' && c <= 'f')) flags |= 0x80;
    return flags;
}

#define TITLE_CTYPE(name, mask) \
    static void title_##name##_import(Cpu *cpu) { cpu->r[0] = title_ascii_mask((u32)cpu->r[1]) & (mask); }
TITLE_CTYPE(isupper, 1)
TITLE_CTYPE(islower, 2)
TITLE_CTYPE(isdigit, 4)
TITLE_CTYPE(isspace, 8)
TITLE_CTYPE(isxdigit, 0x80)
TITLE_CTYPE(isalpha, 0x103)
TITLE_CTYPE(isalnum, 0x107)
#undef TITLE_CTYPE

static void title_tolower_import(Cpu *cpu) { cpu->r[0] = (u32)title_ascii_lower((int)cpu->r[1]); }
static void title_toupper_import(Cpu *cpu) { cpu->r[0] = (u32)title_ascii_upper((int)cpu->r[1]); }
