/* Mirrors the pinned rt_call_guest Win64 frame layout. Validate both
 * ends before the host creates a new frame on the session's guest stack. */
static int title_boundary_stack_fits(u64 low, u64 high, int nested, u64 guest_rsp, u32 arguments) {
    if (high <= low || high - low <= 0x1000 || arguments > 16) return 0;
    const u64 margin = nested ? 0x200 : 0x100;
    const u64 anchor = nested ? guest_rsp : high;
    if (anchor < low || anchor > high || (nested && anchor == high) || anchor - low < margin)
        return 0;
    const u64 top = (anchor - margin) & ~15ull;
    const u64 reserve = ((0x28 + 8ull * (arguments > 4 ? arguments - 4 : 0) + 15) & ~15ull) + 8;
    return top >= low && top - low >= reserve + 0x1000;
}

static int title_boundary_stack_reference(void) {
    const u64 low = 0x10000, high = 0x14000;
    return title_boundary_stack_fits(low, high, 0, 0, 1)
        && title_boundary_stack_fits(low, high, 1, high - 0x500, 6)
        && !title_boundary_stack_fits(low, high, 1, low - 1, 1)
        && !title_boundary_stack_fits(low, high, 1, UINT64_MAX - 15, 1)
        && !title_boundary_stack_fits(low, high, 1, low + 0x1000, 6)
        && !title_boundary_stack_fits(low, high, 0, 0, 17)
        && !title_boundary_stack_fits(low, low + 0x1000, 0, 0, 1);
}
