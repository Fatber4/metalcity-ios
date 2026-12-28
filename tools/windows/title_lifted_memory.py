"""Install guest memory checks in the pinned compiler's generated C units."""

import re
from collections import Counter


ACCESS = re.compile(r"\b((?:s|r|[a-z]{1,2}_)?(?:ldx?|st)(8|16|32|64|128|f|g))\(")
ATOMIC = re.compile(r"\b(__atomic_(?:fetch_(?:add|sub|and|or|xor)|exchange_n|compare_exchange_n|load_n))\(p,")
COPY = re.compile(r"\bmemcpy\(([^,\n]+), ([^,\n]+), (1|2|4|8)\)")
ZERO = re.compile(r"\bmemset\(\(u8\*\)\(r0 & ~63ull\), 0, 64\)")
RAW_BULK = re.compile(r"\b(?:memcpy|memmove|memset|__atomic_\w+)\(")
HOST_LOCAL = re.compile(r"&(?:v|nv|x|y)")
GUEST_OPERAND = re.compile(r"(?:\(u8\*\)r[67]|p)")


def instrument_unit(path, unit):
    guarded, counts = instrument_source(path.read_text(encoding="utf-8"), unit, path.name)
    path.write_text(guarded, encoding="utf-8")
    return counts


def instrument_source(source, unit, name):
    marker = '#include "rt.h"'
    if source.count(marker) != 1:
        raise ValueError(f"{name}: unexpected pinned lift header")
    counts = Counter()
    helpers = {}

    def remember(match):
        helper, width = match.groups()
        helpers[helper] = ("st" in helper, {"f": 4, "g": 8}.get(width) or int(width) // 8)
        counts["scalarAndVector"] += 1
        return "title_checked_" + match[0]

    source = ACCESS.sub(remember, source)

    def atomic(match):
        name = match[1]
        counts["lockedAtomic"] += 1
        access = "TITLE_MEMORY_READ" if name.endswith("_load_n") else "TITLE_MEMORY_READ_WRITE"
        # Keep the pinned builtin and ordering, including failure ordering.
        return f"{name}(TITLE_POINTER(p, sizeof(*p), {access}, sizeof(*p)),"

    def copy(match):
        dest, src, width = match.groups()
        if GUEST_OPERAND.fullmatch(src) and HOST_LOCAL.fullmatch(dest):
            counts["bulkRead"] += 1
            return f"TITLE_COPY_IN({dest}, {src}, {width})"
        if GUEST_OPERAND.fullmatch(dest) and HOST_LOCAL.fullmatch(src):
            counts["bulkWrite"] += 1
            return f"TITLE_COPY_OUT({dest}, {src}, {width})"
        return match[0]

    # Validate raw calls before substituting atomic operands, which keep
    # their original names to preserve the pinned atomic fence macros.
    source = COPY.sub(copy, source)
    source, counts["cacheLineZero"] = ZERO.subn("TITLE_ZERO_CACHE_LINE(r0 & ~63ull)", source)
    remaining = RAW_BULK.finditer(ATOMIC.sub("", source))
    for call in remaining:
        if call[0] != "__atomic_thread_fence(":
            raise ValueError(f"{name}: unclassified raw lifted memory operation {call[0]}")
    source = ATOMIC.sub(atomic, source)
    wrappers = [
        f"#define TITLE_LIFTED_UNIT {unit}", '#include "title_lifted_memory.h"',
        "#ifdef RT_PROBE_ENTRY", "#undef RT_PROBE_ENTRY", "#define RT_PROBE_ENTRY(rva) ((void)0)", "#endif",
    ]
    for name, (write, width) in sorted(helpers.items()):
        align = width if name.startswith(("a_", "t_")) else 1
        access = "TITLE_MEMORY_WRITE" if write else "TITLE_MEMORY_READ"
        args = ", v" if write else ""
        wrappers.append(
            f"#define title_checked_{name}(p{args}) {name}(TITLE_POINTER(p, {width}, {access}, {align}){args})"
        )
    return source.replace(marker, marker + "\n" + "\n".join(wrappers)), counts


def instrument_units(paths):
    return {
        path.name: dict(instrument_unit(path, unit))
        for unit, path in enumerate(sorted(paths), 1)
    }


def patch_host(source):
    """Guard host paths that consume addresses directly from guest registers."""
    for signature, check in (
        ("void rt_dispatch(Cpu *c, u64 target) {", "title_validate_dispatch(c, target);"),
        ("static void import_call(Cpu *c, const RtImport *m) {", "title_validate_import(c, m);"),
        ("u64 rt_call_guest(u64 target, const u64 *args, u32 n, u32 fmask, u64 *xmm0) {",
         "title_validate_callback(rt_cur, n);"),
        ("void rt_monitorx(u64 addr) {", "title_reject_wait_instruction();"),
        ("void rt_mwaitx(u32 ecx, u32 ebx) {", "title_reject_wait_instruction();"),
        ("    *regs = *cb->host;", "title_validate_callback_slot(cb->host->r[4]);"),
    ):
        if source.count(signature) != 1:
            raise ValueError("Pinned lifted host boundary changed")
        if signature.startswith("    "):
            source = source.replace(signature, f"    {check}\n{signature}")
        else:
            source = source.replace(signature, f"{signature}\n  {check}")
    marker = '#include "rt.h"'
    declarations = """
static void title_validate_dispatch(const Cpu *cpu, u64 target);
static void title_validate_import(const Cpu *cpu, const RtImport *entry);
static void title_validate_callback(const Cpu *caller, u32 argc);
static void title_validate_callback_slot(u64 address);
static void title_reject_wait_instruction(void);
"""
    if source.count(marker) != 1:
        raise ValueError("Pinned lifted host header changed")
    return source.replace(marker, marker + declarations)
