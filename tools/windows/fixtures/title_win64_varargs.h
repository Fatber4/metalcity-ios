/* Win64 arguments at an import entry. The caller supplies the only readable
 * guest stack range. The guest va_list never crosses a native variadic ABI. */
typedef struct {
    u64 low, high, next;
} TitleWin64Arguments;

static int title_win64_load_argument(u64 address, u64 low, u64 high, u64 *value) {
    if (address % 8 || address < low || address >= high || high - address < 8) return 0;
    *value = ld64((const void *)address);
    return 1;
}

static int title_win64_stack_argument(const Cpu *cpu, unsigned index, u64 low, u64 high, u64 *value) {
    if (index < 4) return 0;
    u64 offset = 8ull * (index + 1ull); /* Return address plus four home slots. */
    if (cpu->r[4] > UINT64_MAX - offset) return 0;
    return title_win64_load_argument(cpu->r[4] + offset, low, high, value);
}

static int title_win64_next_argument(TitleWin64Arguments *arguments, u64 *value) {
    if (!title_win64_load_argument(arguments->next, arguments->low, arguments->high, value))
        return 0;
    arguments->next += 8;
    return 1;
}
