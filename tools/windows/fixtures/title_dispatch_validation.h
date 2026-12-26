/* BareMetalVI tables may contain interior entries and landing pads in
 * addition to the function starts returned by `funcs`. */
static int title_dispatch_valid(const RtUnit *unit, const u32 *functions, unsigned count,
                                int (*is_code)(const void *, u32), const void *context) {
    if (!unit || !unit->img || !unit->tab || !unit->n || !functions || !is_code || !count || count > 4096 ||
        *unit->n < count || *unit->n > 16384) return 0;
    unsigned n = *unit->n;
    for (unsigned i = 0; i < n; ++i) {
        const RtEntry *entry = &unit->tab[i];
        if (!entry->fn || entry->pad > 1 || !is_code(context, entry->rva) ||
            (i && entry->rva < unit->tab[i - 1].rva)) return 0;
    }
    for (unsigned i = 0; i < count; ++i) {
        unsigned lo = 0, hi = n;
        while (lo < hi) {
            unsigned mid = lo + (hi - lo) / 2;
            if (unit->tab[mid].rva < functions[i]) lo = mid + 1; else hi = mid;
        }
        if (lo == n || unit->tab[lo].rva != functions[i] || unit->tab[lo].pad) return 0;
    }
    return 1;
}
