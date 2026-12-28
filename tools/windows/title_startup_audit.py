"""Verify private full-title inputs and prepare guarded ARM64 object evidence."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import time

from analyze_title import PE, digest
import aot_fixture as aot
import ios_toolchain as ios
import title_batch as batch
from title_import_resolver import ImportResolver
from title_lifted_memory import instrument_source


def contained(root, relative):
    path = root.joinpath(*PureWindowsPath(relative).parts).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError("Path leaves its private workspace")
    return path


def open_inventory(output):
    report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
    if report["configuration"]["revision"] != aot.REVISION or report["executionEnabled"]:
        raise ValueError("Expected the pinned inspection batch")
    path = contained(output, report["inventory"] + "/modules.json")
    inventory = {row["path"]: row for row in json.loads(path.read_text(encoding="utf-8"))}
    return report, inventory


def source_file_receipts(work):
    proof = json.loads((work / "lift.json").read_text(encoding="utf-8"))
    units = sorted(work.glob("tu_*.c"))
    if not units or len(units) != proof["units"] or proof["stubbed"]:
        raise ValueError("Incomplete cached lift")
    expected = {path.name for path in units} | {"rt.h", "table.c", "rt_unit.c", "rt_host.c"}
    if expected != set(proof["sources"]):
        raise ValueError("Cached source set differs from its lift receipt")
    for path in (work / "rt.h", work / "table.c", work / "rt_unit.c", work / "rt_host.c"):
        if digest(path) != proof["sources"][path.name]:
            raise ValueError("Cached runtime source differs from its lift receipt")
    return units, proof["sources"]


def verify_guarded_object(obj, objdump, accesses):
    with obj.open("rb") as stream:
        header = stream.read(32)
    if len(header) != 32 or struct.unpack_from("<4I", header) != (0xfeedfacf, 0x0100000c, 0, 1):
        raise ValueError("Expected an ARM64 Mach-O object")
    relocs = ios.run_tool([objdump, "-r", obj])
    if "BRANCH26" not in relocs or not any(
        "BRANCH26" in line and "___sanitizer_cov_trace_pc" in line for line in relocs.splitlines()
    ):
        raise ValueError("Guarded object lacks cooperative checkpoints")
    if accesses and not any(
        "BRANCH26" in line and "_title_validate_lifted_memory" in line for line in relocs.splitlines()
    ):
        raise ValueError("Guarded object lacks the guest memory check")


def checked_sources(output, row, destination, toolchain=None):
    work = contained(output, row.get("workDirectory") or str(Path(row["relativePath"]).parent.parent))
    units, expected = source_file_receipts(work)
    result = dict(totalUnits=len(units), transformedUnits=0, compiledObjects=0, operations={}, errors=[])
    counts = Counter()
    if toolchain:
        destination.mkdir()
        for name in ("rt.h",):
            (destination / name).write_bytes((work / name).read_bytes())
        name = "title_lifted_memory.h"
        (destination / name).write_bytes((ios.FIXTURES / name).read_bytes())
    for unit_id, unit in enumerate(units, 1):
        try:
            data = unit.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected[unit.name]:
                raise ValueError("Cached unit differs from its lift receipt")
            source, operations = instrument_source(data.decode("utf-8"), unit_id, unit.name)
            counts.update(operations)
            result["transformedUnits"] += 1
            if not toolchain:
                continue
            clang, objdump, sdk = toolchain
            src = destination / unit.name
            src.write_text(source, encoding="utf-8")
            obj = src.with_suffix(".o")
            batch.run([clang, f"--target={ios.TARGET}", "-Oz", "-ffp-contract=off", "-DRT_TSO",
                       "-DRT_NEON_HELPERS", "-fsanitize-coverage=trace-pc,bb,no-prune",
                       "-isysroot", sdk, "-c", src, "-o", obj], obj.with_suffix(".log"), 300)
            verify_guarded_object(obj, objdump, sum(operations.values()))
            result["compiledObjects"] += 1
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            result["errors"].append(dict(unit=unit.name, reason=str(error)))
    result["operations"] = dict(counts)
    return result


def service_slots(slots):
    groups = {"graphics": [], "storage": [], "threads": [], "dynamicLoading": []}
    for slot in slots:
        module, symbol = slot["module"].casefold(), slot["function"]
        record = {"module": slot["module"], "function": symbol}
        if module.startswith(("d3d", "dxgi")):
            groups["graphics"].append(record)
        if module.startswith(("api-ms-win-core-file-", "api-ms-win-crt-filesystem-")):
            groups["storage"].append(record)
        if symbol in {"CreateThread", "_beginthread", "_beginthreadex", "CreateThreadpoolWork", "XTaskQueueCreate"}:
            groups["threads"].append(record)
        if symbol in {"LoadLibraryA", "LoadLibraryW", "LoadLibraryExA", "LoadLibraryExW", "GetProcAddress"}:
            groups["dynamicLoading"].append(record)
    return {group: slots for group, slots in groups.items() if slots}


def unresolved_groups(modules):
    """Keep resource and platform ownership visible when prioritizing imports."""
    groups = {}
    for path, module in modules.items():
        if not module["reachable"]:
            continue
        labels = {"storage": "storage and handles", "threads": "threads, synchronization and TLS",
                  "dynamicLoading": "module lifetime and exports", "graphics": "graphics"}
        services = {
            (row["module"].casefold(), row["function"]): labels[group]
            for group, rows in module["services"].items() for row in rows
        }
        for row in module["ordinaryImports"]:
            if row["classification"] in ("bounded provider in an existing diagnostic", "cross-module export candidate"):
                continue
            provider, symbol = row["module"].casefold(), row["function"]
            group = services.get((provider, symbol))
            if group is None:
                for prefixes, candidate in (
                    (("api-ms-win-crt-", "vcruntime", "msvcp"), "CRT and C++"),
                    (("api-ms-win-core-synch-", "api-ms-win-core-threadpool-",
                      "api-ms-win-core-processthreads-", "api-ms-win-core-fibers-"), "threads, synchronization and TLS"),
                    (("api-ms-win-core-handle-", "api-ms-win-core-file-"), "storage and handles"),
                    (("api-ms-win-core-memory-", "api-ms-win-core-heap-", "xmem"), "guest memory"),
                    (("api-ms-win-core-libraryloader-",), "module lifetime and exports"),
                    (("d3d", "dxgi", "xg_xs"), "graphics"),
                    (("xaudio", "xact", "xapu"), "audio"),
                    (("xinput", "gameinput"), "input"),
                    (("winhttp", "ws2_32", "xsocket"), "HTTP and networking"),
                    (("api-ms-win-core-profile-", "api-ms-win-core-sysinfo-"), "timing and system information"),
                    (("api-ms-win-", "ext-ms-win-", "kernel32"), "Windows API contracts"),
                ):
                    if provider.startswith(prefixes):
                        group = candidate
                        break
            rows = groups.setdefault(group or "Xbox and other platform services", {})
            entry = rows.setdefault((provider, symbol), {"slots": 0, "modules": set()})
            entry["slots"] += 1
            entry["modules"].add(path)
    return {
        group: [dict(provider=provider, symbol=symbol, slots=row["slots"], modules=sorted(row["modules"]))
                for (provider, symbol), row in sorted(entries.items())]
        for group, entries in sorted(groups.items())
    }


def audit(root, output, destination, *, scan_sources=False, compile_dlls=False, upstream=None, llvm=None):
    report, inventory = open_inventory(output)
    previous = report["readiness"]
    upstream_names = {slot["function"] for slots in previous["imports"].values() for slot in slots
                      if slot["classification"] == "upstream symbol candidate, integration unverified"}
    plan = batch.readiness(list(inventory.values()),
                           {"entry": previous["entry"], "truncated": previous["graphTruncated"]},
                           upstream_names)
    resolver = ImportResolver(list(inventory.values()))
    reachable = {path for group in plan["dependencyGroups"] for path in group}
    destination.mkdir(parents=True, exist_ok=False)
    tools = None
    if compile_dlls:
        aot.verify_upstream(upstream)
        clang = ios.find_tool("clang", llvm)
        objdump = ios.find_tool("llvm-objdump", llvm)
        tools = clang, objdump, upstream / "tools/ios/sysroot"
    started = time.monotonic()
    results = {}
    for module_id, row in enumerate(batch.packaged_modules(output, report), 1):
        path = row["path"]
        original = contained(root, path)
        pe = inventory[path]
        if digest(original) != row["inputSHA256"] or row["inputSHA256"] != pe["sha256"]:
            raise ValueError(f"{path}: original PE differs from the private inventory")
        with original.open("rb") as stream:
            facts = PE(stream, original.stat().st_size).startup_metadata()
        if digest(original) != pe["sha256"]:
            raise ValueError(f"{path}: original PE changed during audit")
        delayed = facts.pop("delayImports", [])
        slots = plan["imports"][path]
        item = {
            "inputSHA256": pe["sha256"], "reachable": path in reachable, "entryRVA": pe["entryRVA"],
            "linked": row["stage"] == "linked" and row["stubbed"] == 0,
            "ordinaryClasses": dict(Counter(slot["classification"] for slot in slots)),
            "ordinaryImports": slots,
            "delayImports": [dict(slot, resolution=resolver.resolve(slot["module"], slot["function"])) for slot in delayed],
            "services": service_slots(slots), **facts,
        }
        if item["linked"]:
            library = row["library"]
            if batch.verify_library(contained(output, row["relativePath"]), library["file"]) != library:
                raise ValueError(f"{path}: cached ARM64 library differs from the receipt")
            if (scan_sources or compile_dlls) and path in reachable:
                compiler = tools if path != plan["entry"] else None
                try:
                    item["guardedSources"] = checked_sources(output, row, destination / f"module-{module_id}", compiler)
                except (ValueError, OSError) as error:
                    item["guardedSources"] = {"errors": [{"reason": str(error)}]}
        results[path] = item
        print(f"{path} audited", flush=True)
    status = {
        "schemaVersion": 1, "entry": plan["entry"], "upstreamRevision": aot.REVISION,
        "dependencyGroups": plan["dependencyGroups"], "cycleGroups": plan["cycleGroups"],
        "dynamicLoadingObserved": False, "executableAttempted": False, "modules": results,
        "unresolvedImportGroups": unresolved_groups(results),
        "elapsedSeconds": round(time.monotonic() - started, 3),
    }
    batch.write_json(destination / "startup-audit.json", status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "batch", "destination"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--scan-sources", action="store_true")
    parser.add_argument("--compile-dlls", action="store_true")
    parser.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    parser.add_argument("--upstream", type=Path, default=os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM))
    args = parser.parse_args()
    try:
        audit(args.root.resolve(), batch.private(args.batch), batch.private(args.destination),
              scan_sources=args.scan_sources, compile_dlls=args.compile_dlls,
              upstream=args.upstream.resolve(), llvm=args.llvm_bin)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Startup audit: {error}\n")


if __name__ == "__main__":
    main()
