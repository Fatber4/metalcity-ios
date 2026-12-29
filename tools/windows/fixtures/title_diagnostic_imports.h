/* Debug output follows BareMetalVI-iOS modules/kernel.rs. Encode each
 * validated guest code point before handing a bounded string to the sink. */
static void title_debug_emit(const char *);

static void title_debug_string(Cpu *cpu, unsigned wide) {
    if (!title_active_teb(cpu)) return;
    char text[1025];
    unsigned used = 0;
    const unsigned step = wide ? 2 : 1;
    for (unsigned i = 0; i < 256; ++i) {
        u64 address = cpu->r[1] + (u64)i * step;
        if (address < cpu->r[1] || !title_access(address, step, 0x40000000u, 0)) {
            rt_trap("debug string leaves guest memory");
            return;
        }
        u32 value = wide ? ld16((const void *)address) : *(const u8 *)address;
        if (!value) break;
        if (!wide) { text[used++] = (char)value; continue; }
        if (value >= 0xd800 && value <= 0xdbff) {
            u32 next = 0;
            if (i + 1 < 256 && address <= UINT64_MAX - 2 &&
                title_access(address + 2, 2, 0x40000000u, 0)) next = ld16((const u8 *)address + 2);
            if (next >= 0xdc00 && next <= 0xdfff) {
                value = 0x10000 + ((value - 0xd800) << 10) + next - 0xdc00;
                ++i;
            } else value = 0xfffd;
        } else if (value >= 0xdc00 && value <= 0xdfff) value = 0xfffd;
        if (value < 0x80) text[used++] = (char)value;
        else if (value < 0x800) {
            text[used++] = (char)(0xc0 | (value >> 6));
            text[used++] = (char)(0x80 | (value & 0x3f));
        } else {
            if (value >= 0x10000) {
                text[used++] = (char)(0xf0 | (value >> 18));
                text[used++] = (char)(0x80 | ((value >> 12) & 0x3f));
            } else text[used++] = (char)(0xe0 | (value >> 12));
            text[used++] = (char)(0x80 | ((value >> 6) & 0x3f));
            text[used++] = (char)(0x80 | (value & 0x3f));
        }
    }
    if (used) {
        text[used] = 0;
        title_debug_emit(text);
    }
}

static void title_debug_string_a_import(Cpu *cpu) { title_debug_string(cpu, 0); }
static void title_debug_string_w_import(Cpu *cpu) { title_debug_string(cpu, 1); }
static void title_debugger_present_import(Cpu *cpu) {
    /* The guest has no debugger port. Host diagnostics remain available. */
    cpu->r[0] = 0;
}

static void title_isnan_import(Cpu *cpu) {
    u64 bits = cpu->x[0].q[0] & 0x7fffffffffffffffull;
    cpu->r[0] = bits > 0x7ff0000000000000ull;
}
