"""Prepare private executable layout and guarded entry roots from a cached lift."""
from io import BytesIO
import hashlib
import mmap
from pathlib import PureWindowsPath
import re

from analyze_title import PE
from title_import_resolver import ImportResolver
from title_startup_audit import contained, source_file_receipts


DIRECT = re.compile(r"\bf_([0-9a-f]+)\(c\)")
TOKEN = re.compile(rb'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|/\*.*?\*/|//[^\n]*|[{}]', re.S)
HOOK_SLICE_LIMIT = 48


def function_at(data, start):
    """Extract one top-level definition from the pinned C emission."""
    brace = data.find(b"{", start)
    if brace < 0:
        raise ValueError("Lifted function has no body")
    depth = 1
    for token in TOKEN.finditer(data, brace + 1):
        if token[0] == b"{":
            depth += 1
        elif token[0] == b"}":
            depth -= 1
            if not depth:
                return data[start:token.end()].decode("utf-8")
    raise ValueError("Unterminated lifted function")


def entry_sources(work, roots):
    units, expected = source_file_receipts(work)
    pending = set(roots)
    functions = {}
    for unit in units:
        if not pending:
            break
        with unit.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            found = []
            for rva in sorted(pending):
                marker = f"\nvoid f_{rva:x}(Cpu *c) {{".encode("ascii")
                start = data.find(marker)
                if start >= 0:
                    found.append((rva, start + 1))
            if found and hashlib.sha256(data).hexdigest() != expected[unit.name]:
                raise ValueError("Selected executable lift unit differs from its receipt")
            for rva, start in found:
                if data.find(f"static void fb_{rva:x}(".encode("ascii")) >= 0:
                    raise ValueError("Selected executable root requires a resumable frame")
                functions[rva] = function_at(data, start)
                pending.remove(rva)
    if pending:
        raise ValueError("Cached lift does not contain every executable startup root")
    return functions


def image_layout(pe):
    ranges = [(0, 0, pe.headers)]
    sections = []
    end = pe.headers
    if not 0 < end <= min(pe.size, pe.image_size):
        raise ValueError("Executable headers leave their backing")
    for section in sorted(pe.sections, key=lambda section: section["rva"]):
        rva, source, raw, flags = (section[key] for key in ("rva", "rawOffset", "rawSize", "flags"))
        extent = max(raw, section["virtualSize"])
        if not extent:
            continue
        if rva < end or rva + extent > pe.image_size or (raw and (source < pe.headers or source + raw > pe.size)):
            raise ValueError("Executable section overlaps another region or leaves its backing")
        end = rva + extent
        sections.append((rva, extent, flags))
        if raw:
            ranges.append((rva, source, raw))
    return sections, ranges


def allocation_hook_slice(pe, exports, work):
    """Prepare the exported wrappers and a bounded direct-call slice."""
    export = next((item for item in exports if "__XMemAllocationHooks__" in item["names"]), None)
    if not export:
        return {"present": False}, {}
    rva = export["rva"]
    if export["forwarded"] or rva % 8 or not pe.contains_section(rva, 16, 0x40000000, 0x20000000):
        return {"present": True, "blocker": "allocation hook table is outside readable guest data"}, {}
    try:
        pointers = pe.at("<QQ", rva)
        targets = {pointer - pe.base for pointer in pointers if pointer}
        if not all(pe.contains_section(target, 1, 0x20000000, 0x80000000) for target in targets):
            raise ValueError("allocation hook target is outside executable guest code")
        hooks = entry_sources(work, targets)
    except ValueError as error:
        return {"present": True, "blocker": str(error)}, {}
    frontier = hooks
    coverage_blocker = None
    while frontier:
        direct = {int(value, 16) for body in frontier.values() for value in DIRECT.findall(body)}
        callees = direct.difference(hooks)
        if not callees:
            break
        if len(hooks) + len(callees) > HOOK_SLICE_LIMIT:
            coverage_blocker = "next complete frontier exceeds the checked slice limit"
            break
        if not all(pe.contains_section(target, 1, 0x20000000, 0x80000000) for target in callees):
            coverage_blocker = "direct target leaves executable guest code"
            break
        try:
            frontier = entry_sources(work, callees)
        except ValueError as error:
            coverage_blocker = str(error)
            break
        hooks.update(frontier)
    direct_targets = {int(value, 16) for body in hooks.values() for value in DIRECT.findall(body)}
    return {
        "present": True, "tableRVA": rva, "targets": sorted(targets),
        "orderedTargets": [pointer - pe.base if pointer else 0 for pointer in pointers],
        "checkedTargets": len(targets), "checkedDirectCallees": len(hooks) - len(targets),
        "targetsWithDynamicDispatch": sum(bool(re.search(r"\brt_dispatch\s*\(", body)) for body in hooks.values()),
        "directTargetsOutsideSlice": len(direct_targets.difference(hooks)),
        "directCoverageBlocker": coverage_blocker,
    }, hooks


def build_main(scratch, root, batch, report, inventory, order, modules, runtime_header):
    from title_group_plan import resolve_startup_imports
    from title_inspection import image_header

    entry = report["readiness"]["entry"]
    row = next(item for item in report["modules"] if item["path"] == entry)
    original = contained(root, entry)
    data = original.read_bytes()
    if hashlib.sha256(data).hexdigest() != inventory[entry]["sha256"]:
        raise ValueError("Executable differs from the original PE inventory")
    pe = PE(BytesIO(data), len(data))
    if pe.machine != 0x8664 or pe.characteristics & 0x2000 or not 0 < pe.image_size <= 512 * 1024 * 1024:
        raise ValueError("Expected bounded AMD64 main EXE")
    meta = dict(pe.inventory(), **pe.startup_metadata(), path=entry)
    if "tlsPlanError" in meta or meta["delayImportsPresent"]:
        raise ValueError("Executable TLS or delay imports require additional preparation")
    tls = meta["tlsPlan"]
    callbacks = tls["callbackRVAs"] if tls else []
    roots = sorted(set([pe.entry, *callbacks]))
    if not pe.entry or len(roots) > 16 or not all(pe.contains_section(rva, 1, 0x20000000, 0x80000000) for rva in roots):
        raise ValueError("Invalid executable startup targets")
    work = contained(batch, row["workDirectory"])
    if (work / "rt.h").read_bytes() != runtime_header:
        raise ValueError("Executable lift uses a different runtime ABI")
    selected = entry_sources(work, roots)
    hook_plan, hook_functions = allocation_hook_slice(pe, meta["exports"], work)
    selected.update(hook_functions)
    roots = sorted(selected)
    pending = set()

    def replace_direct(match):
        rva = int(match[1], 16)
        if rva in selected:
            return match[0]
        pending.add(rva)
        return f"rt_dispatch(c, (u64)IMG + 0x{rva:x}ull)"

    rendered = [DIRECT.sub(replace_direct, selected[rva]) for rva in roots]
    source = scratch / "groupmain_tu_00000.c"
    source.write_text(
        '#define IMG groupmain_IMG\n#include "rt.h"\n'
        f'#define IMAGE_BASE 0x{pe.base:x}ull\n'
        + "".join(f"void f_{rva:x}(Cpu *c);\n" for rva in roots)
        + "\n".join(rendered), encoding="utf-8",
    )
    table = scratch / "groupmain_unit.c"
    table.write_text(
        '#include "rt.h"\n'
        + "".join(f"void f_{rva:x}(Cpu *c);\n" for rva in roots)
        + "u8 *groupmain_IMG;\n"
        + "static const RtEntry table[] = {"
        + ",".join(f"{{0x{rva:x}u, f_{rva:x}, 0}}" for rva in roots)
        + "};\nstatic const unsigned count = sizeof table / sizeof *table;\n"
        + "const RtUnit groupmain_rt_unit = {&groupmain_IMG, table, &count};\n", encoding="utf-8",
    )
    sections, ranges = image_layout(pe)
    resolver = ImportResolver(list(inventory.values()))
    bindings, targets, indices, missing, details = resolve_startup_imports(meta["imports"], resolver, order, modules,
                                                                          storage=True)
    expected_slots = [(slot["iatRVA"], pe.at("<Q", slot["iatRVA"])[0]) for slot in meta["imports"]]
    if len({rva for rva, _ in expected_slots}) != len(expected_slots):
        raise ValueError("Duplicate executable IAT slot")
    header = image_header("groupmain", (pe.base, None, sections, [], [r for r, _ in expected_slots], []),
                          roots, bindings, targets, PureWindowsPath(entry).name, meta,
                          provider_indices=indices, external=(pe, expected_slots))
    if callbacks:
        header += "static const u32 main_tls_callbacks[] = {" + ",".join(map(str, callbacks)) + "};\n"
    header += "static const TitleRawRange startup_main_ranges[] = {" + ",".join(
        f"{{{rva}u,{offset}u,{size}u}}" for rva, offset, size in ranges
    ) + "};\n"
    reloc_rva, reloc_bytes = pe.directory(5)
    header += f"#define TITLE_MAIN_FILE_BYTES {len(data)}u\n"
    header += f"#define TITLE_MAIN_RELOC_RVA {reloc_rva}u\n#define TITLE_MAIN_RELOC_BYTES {reloc_bytes}u\n"
    header += f"#define TITLE_MAIN_RELOC_COUNT {meta['relocations'].get('10', 0)}u\n"
    if "orderedTargets" in hook_plan:
        header += f"#define TITLE_MAIN_XMEM_TABLE_RVA {hook_plan['tableRVA']}u\n"
        header += "static const u32 startup_main_xmem_targets[2] = {" + \
            ",".join(f"{rva}u" for rva in hook_plan["orderedTargets"]) + "};\n"
    if not 65536 <= pe.stack_reserve <= 8 * 1024 * 1024 or not 0 < pe.stack_commit <= pe.stack_reserve:
        raise ValueError("Executable initial stack exceeds the controlled runtime limits")
    header += f"#define TITLE_MAIN_STACK_BYTES {pe.stack_reserve}u\n"
    # Compiling the first allocator dependencies and checking their dispatch
    # entries does not authorize calling them or the executable entry.
    header += "#define TITLE_MAIN_COMPLETE 0\n"
    tls_values = [tls[key] if tls else 0 for key in
                  ("templateRVA", "templateBytes", "zeroFillBytes", "alignment", "indexRVA")]
    tls_literal = ",".join(map(str, tls_values))
    plan = f"{{0,1,{tls_literal},{len(callbacks)},{'main_tls_callbacks' if callbacks else 'NULL'}}}"
    audit = dict(name=PureWindowsPath(entry).name, path=entry, inputSHA256=row["inputSHA256"],
                 imports=len(bindings), staticUnresolved=len(missing),
                 firstUnresolved=f'{missing[0]["module"]}!{missing[0]["function"]}' if missing else None,
                 imageBytes=pe.image_size, entryRVA=hex(pe.entry), isExecutable=True, selectedFunctions=len(roots),
                 liftedFunctions=row["functions"], externalFileBytes=len(data), stackReserve=pe.stack_reserve,
                 directTargetsOutsideSlice=len(pending), expectedRelocations=meta["relocations"].get("10", 0),
                 allocationHooks=hook_plan)
    return header, [source, table], audit, plan, missing, details
