#include "title_lifted_memory.h"

typedef struct {
    u64 address, width, checks;
    u32 access, unit, line;
} TitleMemoryReport;

static _Thread_local TitleMemoryReport title_memory;

static int title_stack_range(u64 address, size_t width) {
    return tl_lo && tl_hi && address >= (u64)tl_lo &&
           address < (u64)tl_hi && width <= (u64)tl_hi - address;
}

__attribute__((noinline))
void title_validate_lifted_memory(u64 address, size_t width, unsigned access,
                                  unsigned alignment, unsigned unit, unsigned line) {
    ++title_memory.checks;
    if (title_boundary_active && title_session_teb && title_session_teb == tl_gs &&
        address && width && width <= UINT32_MAX && width - 1 <= UINT64_MAX - address &&
        alignment && !(address % alignment)) {
        u32 required = (access & TITLE_MEMORY_READ ? 0x40000000u : 0) |
                       (access & TITLE_MEMORY_WRITE ? 0x80000000u : 0);
        u32 forbidden = access & TITLE_MEMORY_WRITE ? 0x20000000u : 0;
        if (title_access(address, (u32)width, required, forbidden)) return;
        /* The guest can read the minimal TEB. The HLE owns its updates. */
        if (access == TITLE_MEMORY_READ &&
            title_in_storage(address, (u32)width, tl_gs, TITLE_TEB_BYTES)) return;
    }
    title_memory.address = address;
    title_memory.width = width;
    title_memory.access = access;
    title_memory.unit = unit;
    title_memory.line = line;
    title_boundary_stop(METALCITY_BOUNDARY_MEMORY, access);
    rt_trap("lifted memory access outside a guest supervisor");
    __builtin_unreachable();
}

static void title_validate_callback_slot(u64 address) {
    if (title_boundary_active && !title_stack_range(address, 8))
        title_seh_fail(TITLE_SEH_BAD_STACK);
}

static void title_validate_callback(const Cpu *caller, u32 argc) {
    if (title_boundary_active &&
        !title_boundary_stack_fits((u64)tl_lo, (u64)tl_hi, caller != NULL,
                                   caller ? caller->r[4] : 0, argc))
        title_seh_fail(TITLE_SEH_BAD_STACK);
}

static void title_validate_dispatch(const Cpu *cpu, u64 target) {
    if (!title_boundary_active) return;
    title_validate_callback_slot(cpu->r[4]);
    u64 offset = target - (u64)imp_area;
    if (!(offset % 16) && offset / 16 < n_imps) return;
    for (unsigned index = 0, count = images_n(); index < count; ++index) {
        const RtImg *mapping = &images[index];
        u64 rva = target - (u64)mapping->base;
        if (rva >= mapping->size) continue;
        if (!title_module_dynamic_available((u64)mapping->base)) break;
        const RtEntry *entry = lookup(mapping, (u32)rva);
        if (entry && !entry->pad) return;
        break;
    }
    title_boundary_stop(METALCITY_BOUNDARY_BAD_TARGET, 0);
}

static void title_validate_import(const Cpu *cpu, const RtImport *entry) {
    if (!title_boundary_active) return;
    title_validate_callback_slot(cpu->r[4]);
    if (!entry->raw) title_seh_fail(TITLE_SEH_UNSUPPORTED);
    ++title_boundary_active->result->imports;
}

static void title_reject_wait_instruction(void) {
    if (title_boundary_active) title_seh_fail(TITLE_SEH_UNSUPPORTED);
}
