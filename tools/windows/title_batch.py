"""Prepare local PE images with one pinned RT_MULTI runtime. Never run guest code."""

import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
import hashlib
import json
import mmap
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
import time
import zipfile

from analyze_title import analyze, dependency_report, digest
import aot_fixture as aot
import ios_toolchain as ios
from title_aot import peak_working_set
from title_import_resolver import ImportResolver
from title_inspection import binding_for

PRIVATE = aot.ROOT / "build/title-full"
MARKER = b"MetalCity full title preparation v1"
STARTUP_MARKER = b"MetalCity combined startup diagnostic v1"
MANIFEST = "MetalCityFullTitle.json"
RUNTIME = "librt.dylib"
MAX_BINARY = 1024 * 1024 * 1024
MAX_IMAGE = 512 * 1024 * 1024
# The pinned rt_host.c has a fixed 32-image registry.
MAX_MODULES = 32
GIB = 1024 ** 3
SWITCH_PATCH = Path(__file__).with_name("patches") / "baremetalvi-switch-tables.patch"


def private(path):
    path = path.resolve()
    if not path.is_relative_to(PRIVATE.resolve()):
        raise ValueError(f"Store private title artifacts under {PRIVATE}")
    return path


def write_json(path, value):
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def run(command, log, timeout, *, env=None, metrics=None):
    start = time.monotonic()
    arguments = [os.fspath(arg) for arg in command]
    with log.open("wb") as stream:
        if metrics is not None and os.name == "nt":
            with subprocess.Popen(arguments, stdout=stream, stderr=subprocess.STDOUT, env=env) as process:
                try:
                    process.wait(timeout=timeout)
                except BaseException:
                    process.kill()
                    process.wait()
                    raise
                metrics["peakProcessWorkingSetBytes"] = peak_working_set(process) or None
                status = process.returncode
        else:
            status = subprocess.run(arguments, stdout=stream, stderr=subprocess.STDOUT,
                                    timeout=timeout, env=env).returncode
    if status:
        raise ValueError(f"{Path(command[0]).name} exit {status}. See {log.name}.")
    return round(time.monotonic() - start, 3)


def windows_memory():
    if os.name != "nt":
        return None
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (field, ctypes.c_uint64) for field in ("physical", "available", "pageFile",
                                                 "availablePageFile", "virtual",
                                                 "availableVirtual", "extendedVirtual")
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.available


def dylib_name(path):
    name = PureWindowsPath(path).name.casefold()
    if not re.fullmatch(r"[a-z0-9._+-]{1,120}\.(?:exe|dll)", name):
        raise ValueError("Invalid PE name for a lifted library")
    return f"lib{name}.dylib"


def verify_library(path, name, *, runtime=False):
    size = path.stat().st_size
    if not 0 < size <= MAX_BINARY:
        raise ValueError(f"Invalid Mach-O size for {name}")
    dependencies = (ios.SYSTEM_LIBRARY,) if runtime else (f"@rpath/{RUNTIME}", ios.SYSTEM_LIBRARY)
    exports = (b"_rt_image_add", b"_rt_thread_init", b"_rt_call_guest") if runtime else (b"_rt_unit",)
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        info = ios.inspect_macho(data, expected_install_name=f"@rpath/{name}",
                                 expected_dependencies=dependencies, required_exports=exports,
                                 forbid_initializers=True)
    if info["codeSignatureCommandPresent"]:
        raise ValueError(f"Expected unsigned library {name}")
    return {"file": name, "bytes": size, "sha256": digest(path)}


def order_modules(modules, entry, graph):
    reachable = {row["path"] for row in graph["modules"]}

    def priority(module):
        name = PureWindowsPath(module["path"]).name.casefold()
        if module["path"] == entry:
            return 6
        if name in {"amd_fidelityfx_loader_xbox.dll", "vcruntime140.dll"}:
            return 0
        if name == "msvcp140_codecvt_ids.dll":
            return 1
        if name.startswith(("msvcp", "vcruntime", "vccorlib", "concrt", "vcomp")):
            return 2
        if name.startswith("amd_fidelityfx"):
            return 3
        return 4 if module["path"] in reachable else 5

    return sorted(modules, key=lambda row: (priority(row), row["path"].casefold()))


def import_classification(slot, resolution, upstream_names):
    status = resolution["status"]
    if status == "local export candidate":
        return "cross-module export candidate"
    if binding_for(slot) or status == "implemented with limitations":
        return "bounded provider in an existing diagnostic"
    if slot["function"] in upstream_names:
        return "upstream symbol candidate, integration unverified"
    if status == "API-set mapping unverified" or "API-set candidate" in status:
        return "API-set mapping unverified"
    if status in {"unsupported local module architecture", "invalid module name",
                  "invalid forwarder", "forwarder cycle", "forwarder depth limit"}:
        return "unsupported static resolution"
    return "unresolved"


def readiness(modules, graph, upstream_names=()):
    resolver = ImportResolver(modules)
    edges = {}
    imports = {}
    by_path = {row["path"]: row for row in modules}
    for row in modules:
        path = row["path"]
        slots = []
        for item in row["imports"]:
            resolved = resolver.resolve(item["module"], item["function"])
            slots.append(dict(item, resolution=resolved,
                              classification=import_classification(item, resolved, upstream_names)))
        imports[path] = slots
        edges[path] = sorted({target for slot in slots for target in slot["resolution"]["paths"]
                              if target != path})

    groups = dependency_groups(graph["entry"], edges)
    reachable = sorted(path for group in groups for path in group)
    cycles = [group for group in groups if len(group) > 1]
    attach_order = [path for group in groups for path in group if path != graph["entry"]]
    unique = {(slot["module"].casefold(), slot["function"])
              for path in reachable for slot in imports[path]}
    counts = Counter(slot["classification"] for path in reachable for slot in imports[path])
    return {
        "entry": graph["entry"], "entryRVA": by_path[graph["entry"]]["entryRVA"],
        "reachableCount": len(reachable), "graphTruncated": graph["truncated"],
        "attachOrder": attach_order, "cycles": sorted(path for group in cycles for path in group),
        "dependencyGroups": groups, "cycleGroups": cycles,
        "guestImageBytes": sum(by_path[path]["imageSize"] for path in reachable),
        "importSlots": sum(len(imports[path]) for path in reachable),
        "uniqueImports": len(unique),
        "importClasses": dict(counts),
        "runtimeBindingsVerified": 0,
        "dynamicImportsInspected": False,
        "staticCrossModuleCandidates": sum(
            slot["resolution"]["status"] == "local export candidate"
            for path in reachable for slot in imports[path]
        ),
        "tlsModules": [path for path in reachable if by_path[path]["tls"]],
        "delayLoadModules": [path for path in reachable if by_path[path]["delayImportsPresent"]],
        "exceptionModules": [path for path in reachable if by_path[path]["exceptionDirectoryBytes"]],
        "edges": edges, "imports": imports,
    }


def dependency_groups(entry, edges):
    """Return strongly connected groups in dependency-first order."""
    numbers, low_links, stack, active, groups = {}, {}, [], set(), []

    def visit(path):
        numbers[path] = low_links[path] = len(numbers)
        stack.append(path)
        active.add(path)
        for target in edges[path]:
            if target not in numbers:
                visit(target)
                low_links[path] = min(low_links[path], low_links[target])
            elif target in active:
                low_links[path] = min(low_links[path], numbers[target])
        if low_links[path] == numbers[path]:
            group = []
            while True:
                item = stack.pop()
                active.remove(item)
                group.append(item)
                if item == path:
                    break
            groups.append(sorted(group))

    visit(entry)
    return groups


def module_startup_plan(row, reachable, slots, dependencies, packaged):
    classes = Counter(slot["classification"] for slot in slots)
    providers = classes["bounded provider in an existing diagnostic"]
    exports = classes["cross-module export candidate"]
    dynamic_load = {"LoadLibraryA", "LoadLibraryW", "LoadLibraryExA", "LoadLibraryExW",
                    "GetProcAddress", "LdrLoadDll", "LdrGetProcedureAddress"}
    thread_start = {"CreateThread", "CreateRemoteThread", "CreateThreadpoolWork",
                    "_beginthread", "_beginthreadex", "XTaskQueueCreate"}
    runtime_requests = dict(Counter(
        category for slot in slots
        for category, matches in (
            ("dynamic library resolution", slot["function"] in dynamic_load),
            ("thread or work creation", slot["function"] in thread_start),
            ("graphics API entry", slot["module"].casefold().startswith(("d3d", "dxgi"))),
        ) if matches
    ))
    blockers = []
    if not packaged:
        blockers.append("ARM64 library absent")
    if providers + exports < len(slots):
        blockers.append(f"{len(slots) - providers - exports} ordinary slots lack a bounded provider or local export candidate")
    if slots:
        blockers.append("full-title live IAT verification pending")
    if row["tls"]:
        blockers.append("PE TLS storage and callbacks pending")
    if row["delayImportsPresent"]:
        blockers.append("delay imports pending")
    if row["exceptionDirectoryBytes"]:
        blockers.append("module-specific exception handlers and landing pads need execution validation")
    if "dynamic library resolution" in runtime_requests:
        blockers.append("resolve late-loaded modules and symbols in the guest registry")
    if "thread or work creation" in runtime_requests:
        blockers.append("guest thread or work callbacks and TLS lifecycle pending")
    if "graphics API entry" in runtime_requests:
        blockers.append("graphics API device and resource lifecycle pending")
    if row["entryRVA"]:
        blockers.append("owned execution session and guest memory checks pending")
    return {
        "reachable": reachable,
        "ordinarySlots": len(slots),
        "boundedProviderCandidates": providers,
        "localExportCandidates": exports,
        "dependencies": dependencies,
        "runtimeRequests": runtime_requests,
        "blockers": blockers,
    }


class Builder:
    def __init__(self, output, upstream, llvm, jobs, optimization, timeout, *, lift_config=None, compiler=None):
        self.output, self.upstream = output, upstream
        self.jobs, self.timeout = jobs, timeout
        self.clang, self.linker, self.objdump, versions = ios.get_toolchain(llvm)
        cargo = Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve()
        self.compiler = (compiler or aot.prepare_recompiler(upstream, cargo)) if lift_config is None else None
        self.env = {key: value for key, value in os.environ.items()
                    if not key.upper().startswith("BAREMETAL_")}
        self.env["BAREMETAL_LIFT_JOBS"] = str(jobs)
        self.flags = [f"--target={ios.TARGET}", f"-O{optimization}", "-ffp-contract=off",
                      "-mcpu=apple-m1", "-DRT_TSO", "-DRT_NEON_HELPERS", "-isysroot",
                      str(upstream / "tools/ios/sysroot")]
        self.config = {
            "schemaVersion": 1, "revision": aot.REVISION, "rust": aot.RUST, "llvm": versions,
            "toolSHA256": {tool.name: digest(tool) for tool in (
                self.clang, self.linker, self.objdump
            )},
            "flags": self.flags, "liftUnitFunctions": 2000, "inputPolicy": "original-pe",
        }
        if self.compiler is not None:
            self.config["toolSHA256"][self.compiler.name] = digest(self.compiler)
        else:
            aot.verify_upstream(upstream)
            compiler_name = "baremetal-recomp.exe" if os.name == "nt" else "baremetal-recomp"
            self.config["toolSHA256"][compiler_name] = lift_config["toolSHA256"][compiler_name]
            expected = dict(lift_config, flags=[
                f"-O{optimization}" if re.fullmatch(r"-O[012z]", flag) else flag
                for flag in lift_config["flags"]
            ])
            if self.config != expected:
                raise ValueError("Cached lift configuration differs beyond the optimization level")
        config_key = hashlib.sha256(json.dumps(self.config, sort_keys=True).encode()).hexdigest()[:20]
        self.cache = output / "cache" / config_key
        self.cache.mkdir(parents=True, exist_ok=True)
        self.runtime = None

    def lift(self, source, pe_hash, work):
        work.mkdir(parents=True, exist_ok=True)
        if digest(source) != pe_hash:
            raise ValueError("PE changed since inventory")
        proof = work / "lift.json"
        # A completed lift is tied to its source hash by the cache directory.
        if proof.exists():
            saved = json.loads(proof.read_text(encoding="utf-8"))
            files = sorted(work.glob("tu_*.c")) + [work / name for name in ("rt.h", "table.c", "rt_unit.c", "rt_host.c")]
            if saved["sources"] == {p.name: digest(p) for p in files if p.is_file()}:
                return saved
        seconds = run([self.compiler, "lift-split", source, work, "2000"],
                      work / "lift.log", self.timeout, env=self.env)
        if digest(source) != pe_hash:
            raise ValueError("PE changed during lifting")
        log = (work / "lift.log").read_text(encoding="utf-8", errors="replace")
        summary = re.search(r"(\d+) functions, (\d+) lifted, (\d+) stubbed, (\d+) units", log)
        units = sorted(work.glob("tu_*.c"))
        if not summary:
            raise ValueError("Missing lift summary")
        functions, lifted, stubs, count = map(int, summary.groups())
        if not units or count != len(units) or functions != lifted + stubs:
            raise ValueError("Lift summary disagrees with generated units")
        files = units + [work / name for name in ("rt.h", "table.c", "rt_unit.c", "rt_host.c")]
        saved = {"functions": functions, "lifted": lifted, "stubbed": stubs, "units": count,
                 "generatedBytes": sum(p.stat().st_size for p in files),
                 "liftSeconds": seconds, "sources": {p.name: digest(p) for p in files}}
        write_json(proof, saved)
        return saved

    def compile(self, source, output, *, host=False):
        output.mkdir(exist_ok=True)
        obj = output / f"{source.stem}.o"
        stamp = obj.with_suffix(".json")
        inputs = [digest(source), digest(source.parent / "rt.h")]
        if stamp.exists() and obj.exists():
            record = json.loads(stamp.read_text(encoding="utf-8"))
            if record["inputs"] == inputs and record["sha256"] == digest(obj):
                if "textBytes" not in record:
                    record["textBytes"] = self.text_bytes(obj)
                    write_json(stamp, record)
                return obj, record["seconds"], record["textBytes"], record.get("peakProcessWorkingSetBytes")
        pending = obj.with_suffix(".pending.o")
        metrics = {}
        seconds = run([self.clang, *self.flags, *(["-DRT_MULTI"] if host else []),
                       "-c", source, "-o", pending], obj.with_suffix(".log"), self.timeout, metrics=metrics)
        pending.replace(obj)
        text_bytes = self.text_bytes(obj)
        write_json(stamp, {"inputs": inputs, "sha256": digest(obj), "seconds": seconds,
                           "textBytes": text_bytes, **metrics})
        return obj, seconds, text_bytes, metrics.get("peakProcessWorkingSetBytes")

    def text_bytes(self, obj):
        sections = ios.run_tool([self.objdump, "-h", obj])
        return sum(int(size, 16) for size in re.findall(
            r"^\s*\d+\s+__text\s+([0-9a-fA-F]+)\s", sections, re.MULTILINE))

    def symbols(self, objects, output):
        undefined, defined = set(), set()
        for start in range(0, len(objects), 64):
            log = output / f"symbols-{start}.log"
            run([self.objdump, "--syms", *objects[start:start + 64]], log, self.timeout)
            with log.open(encoding="utf-8", errors="replace") as stream:
                for line in stream:
                    if re.match(r"^[0-9a-fA-F]{16}\s", line):
                        (undefined if "*UND*" in line else defined).add(line.split()[-1])
        return undefined - defined

    def link(self, objects, output, name, *, runtime=None):
        inputs = [digest(p) for p in objects + ([runtime] if runtime else [])]
        library, receipt = output / name, output / "link.json"
        if receipt.exists() and library.exists():
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            if saved["inputs"] == inputs and saved["binary"] == verify_library(library, name, runtime=runtime is None):
                return library, saved["binary"], saved["seconds"]
        symbols = output / "system.txt"
        # The link includes shared runtime exports and generated system stubs.
        external = self.symbols(objects + ([runtime] if runtime else []), output)
        symbols.write_text("\n".join(sorted(external)) + "\n", encoding="utf-8")
        stubs = output / "interfaces"
        run([sys.executable, self.upstream / "tools/ios/link_stubs.py", "--out", stubs, symbols],
            output / "interfaces.log", self.timeout)
        filelist = output / "objects.txt"
        filelist.write_text("\n".join(p.as_posix() for p in objects) + "\n", encoding="utf-8")
        pending = output / "pending.dylib"
        seconds = run([self.linker, "-dylib", "-arch", "arm64", "-platform_version", "ios", "17.0", "17.0",
                       "-install_name", f"@rpath/{name}", "-no_adhoc_codesign", "-undefined", "error",
                       "-o", pending, "-filelist", filelist, *([runtime] if runtime else []),
                       *sorted(stubs.glob("*.tbd"))], output / "link.log", self.timeout)
        binary = verify_library(pending, name, runtime=runtime is None)
        pending.replace(library)
        write_json(receipt, {"inputs": inputs, "binary": binary, "seconds": seconds})
        return library, binary, seconds

    def build_module(self, source, row, result, lift_only, checkpoint):
        name = dylib_name(row["path"])
        key = hashlib.sha256(row["path"].encode()).hexdigest()[:16]
        work = self.cache / key / row["sha256"]
        result["workDirectory"] = work.relative_to(self.output).as_posix()
        checkpoint()
        state = self.lift(source, row["sha256"], work)
        result.update({k: v for k, v in state.items() if k != "sources"})
        result["stage"] = "lifted"
        checkpoint()
        if lift_only:
            return
        header_hash = state["sources"]["rt.h"]
        if self.runtime is None:
            # One runtime owns dispatch, image registration and guest thread state.
            host = self.cache / "runtime" / header_hash
            host.mkdir(parents=True, exist_ok=True)
            for filename in ("rt.h", "rt_host.c"):
                destination = host / filename
                if not destination.exists() or digest(destination) != state["sources"][filename]:
                    shutil.copyfile(work / filename, destination)
            obj, seconds, _, peak = self.compile(host / "rt_host.c", host, host=True)
            runtime, info, link_seconds = self.link([obj], host, RUNTIME)
            self.runtime = (runtime, dict(info, relativePath=runtime.relative_to(self.output).as_posix(),
                                          compileSeconds=seconds, linkSeconds=link_seconds,
                                          peakCompilerProcessWorkingSetBytes=peak), header_hash)
        _, _, runtime_header = self.runtime
        if runtime_header != header_hash:
            raise ValueError("Generated rt.h differs from the shared runtime ABI")
        self.compile_lift(work, work / "objects", name, result, checkpoint)

    def compile_lift(self, work, objects, name, result, checkpoint):
        runtime = self.runtime[0]
        sources = sorted(work.glob("tu_*.c")) + [work / "table.c", work / "rt_unit.c"]
        objects.mkdir(parents=True, exist_ok=True)
        compiled = {}
        text_bytes = 0
        started = time.monotonic()
        available = windows_memory()
        # A large optimized unit can use close to 3 GiB. Keep a reserve for
        # Windows and recheck available memory before adding more workers.
        concurrency = min(self.jobs, max(1, (available - 3 * GIB) // (3 * GIB))) if available is not None else self.jobs
        result.update(compileJobs=concurrency, compileStartAvailableRAMBytes=available)
        remaining = iter(sources)
        running = {}
        exhausted = False
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            try:
                while running or not exhausted:
                    while len(running) < concurrency and not exhausted:
                        available = windows_memory()
                        if running and available is not None and available < 6 * GIB:
                            break
                        source = next(remaining, None)
                        if source is None:
                            exhausted = True
                            break
                        running[pool.submit(self.compile, source, objects)] = source
                    if not running:
                        break
                    finished, _ = wait(running, return_when=FIRST_COMPLETED)
                    for future in finished:
                        source = running.pop(future)
                        obj, seconds, size, peak = future.result()
                        compiled[source] = (obj, seconds, peak)
                        text_bytes += size
                        if len(sources) >= 20 and len(compiled) % 20 == 0:
                            print(f"{name}: {len(compiled)}/{len(sources)} checked objects", flush=True)
                        if text_bytes > MAX_BINARY:
                            result.update(compiledUnits=len(compiled), nativeTextBytes=text_bytes)
                            raise ValueError("Native text exceeds the 1 GiB package limit. Rerun with compiler optimization.")
            except BaseException:
                # Preserve completed receipts and stop scheduling untouched units.
                pool.shutdown(wait=True, cancel_futures=True)
                raise
        ordered = [compiled[source] for source in sources]
        result.update(stage="compiled", compiledUnits=len(ordered), nativeTextBytes=text_bytes,
                      compileSeconds=round(sum(seconds for _, seconds, _ in ordered), 3),
                      compileWallSeconds=round(time.monotonic() - started, 3),
                      peakCompilerProcessWorkingSetBytes=max((peak for _, _, peak in ordered if peak), default=None),
                      compilerMemorySamples=sum(peak is not None for _, _, peak in ordered),
                      objectBytes=sum(path.stat().st_size for path, _, _ in ordered))
        checkpoint()
        library, info, seconds = self.link([path for path, _, _ in ordered], objects, name, runtime=runtime)
        result.update(stage="linked", library=info, linkSeconds=seconds,
                      relativePath=library.relative_to(self.output).as_posix())


def recompile_cached(output, module, upstream, llvm, jobs, optimization, timeout):
    """Compile a recorded lift with a different optimization level and the same runtime."""
    manifest = output / "batch-report.json"
    report = json.loads(manifest.read_text(encoding="utf-8"))
    if report["schemaVersion"] != 1 or report["executionEnabled"]:
        raise ValueError("Expected an inspection-only full-title report")
    saved = [row for row in report["modules"] if row["path"].casefold() == module.casefold()]
    if len(saved) != 1 or saved[0]["stage"] not in {"lifted", "compiled", "linked"}:
        raise ValueError("Choose a module with a completed lift")
    row = saved[0]
    work = (output / row["workDirectory"]).resolve()
    if not work.is_relative_to(output) or work.name != row["inputSHA256"]:
        raise ValueError("Cached lift does not match the recorded PE identity")
    proof = json.loads((work / "lift.json").read_text(encoding="utf-8"))
    units = sorted(work.glob("tu_*.c"))
    sources = units + [work / name for name in ("rt.h", "table.c", "rt_unit.c", "rt_host.c")]
    if (len(units) != row["units"] or len(units) != proof["units"] or
            proof["sources"] != {path.name: digest(path) for path in sources}):
        raise ValueError("Cached generated C differs from its lift receipt")
    for key in ("functions", "lifted", "stubbed", "generatedBytes"):
        if row[key] != proof[key]:
            raise ValueError("Cached lift statistics differ from the batch report")
    runtime = report["runtime"]
    if not runtime:
        raise ValueError("The cached batch has no shared runtime")
    library = (output / runtime["relativePath"]).resolve()
    if not library.is_relative_to(output):
        raise ValueError("Cached runtime leaves the batch directory")
    info = verify_library(library, RUNTIME, runtime=True)
    if any(runtime[key] != value for key, value in info.items()):
        raise ValueError("Cached runtime differs from the batch report")
    for name in ("rt.h", "rt_host.c"):
        if digest(library.parent / name) != proof["sources"][name]:
            raise ValueError(f"Cached runtime ABI source differs for {name}")
    builder = Builder(output, upstream, llvm, jobs, optimization, timeout,
                      lift_config=report["configuration"])
    builder.runtime = library, runtime, proof["sources"]["rt.h"]
    target = builder.cache / "recompiled" / work.parent.name / work.name
    result = dict(row, nativeConfiguration=builder.config)
    result.pop("error", None)
    print(f"Compiling {module} from {len(units)} validated cached units with -O{optimization}", flush=True)
    # Keep the last complete report available while incremental objects are built.
    builder.compile_lift(work, target, dylib_name(row["path"]), result, lambda: None)
    row.update(result)
    row.pop("error", None)
    write_json(manifest, report)
    print(f"{module} linked, {row['library']['bytes']} bytes", flush=True)


def repair_path(output, row):
    name = hashlib.sha256(row["path"].encode()).hexdigest()[:16]
    return output / "repairs" / digest(SWITCH_PATCH)[:20] / name / row["inputSHA256"]


def patched_lifter(output, upstream, timeout):
    aot.verify_upstream(upstream)
    patch = SWITCH_PATCH.read_bytes()
    sources = output / "sources"
    if not sources.exists():
        run(["git", "clone", "--shared", "--no-checkout", upstream, sources],
            output / "checkout.log", timeout)
        run(["git", "-C", sources, "-c", "core.hooksPath=" + os.devnull,
             "checkout", "--detach", aot.REVISION], output / "checkout.log", timeout)
        run(["git", "-C", sources, "apply", "--whitespace=nowarn", SWITCH_PATCH],
            output / "patch.log", timeout)
    revision = ios.run_tool(["git", "-C", sources, "rev-parse", "HEAD"]).strip()
    diff = subprocess.check_output(["git", "-C", sources, "diff", "--full-index", "--binary", "HEAD"])
    if revision != aot.REVISION or diff != patch:
        raise ValueError("Isolated switch-table lifter source differs from the pinned patch")
    cargo = output / "cargo"
    run(["cargo", f"+{aot.RUST}", "build", "--release", "--locked", "--target-dir", cargo,
         "--manifest-path", sources / "Cargo.toml", "-p", "baremetal-recomp"],
        output / "cargo.log", timeout)
    return cargo / "release" / ("baremetal-recomp.exe" if os.name == "nt" else "baremetal-recomp")


def repair_module(root, output, module, upstream, llvm, jobs, optimization, timeout):
    report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
    if report["schemaVersion"] != 1 or report["executionEnabled"] or report["configuration"]["revision"] != aot.REVISION:
        raise ValueError("Expected an inspection-only full-title report using the pinned runtime")
    row = next((row for row in report["modules"] if row["path"].casefold() == module.casefold()), None)
    if row is None:
        raise ValueError("Module is absent from the batch inventory")
    source = root.joinpath(*PureWindowsPath(row["path"]).parts).resolve()
    if not source.is_relative_to(root) or source.stat().st_size > MAX_IMAGE or digest(source) != row["inputSHA256"]:
        raise ValueError("Original PE identity differs from the batch inventory")
    runtime = report["runtime"]
    library = (output / runtime["relativePath"]).resolve()
    if not library.is_relative_to(output):
        raise ValueError("Batch runtime leaves its directory")
    observed = verify_library(library, RUNTIME, runtime=True)
    if any(runtime[key] != value for key, value in observed.items()):
        raise ValueError("Batch runtime differs from its manifest")
    workspace = repair_path(output, row)
    with workspace_lock(workspace):
        tool_dir = workspace.parents[1] / "tool"
        with workspace_lock(tool_dir):
            compiler = patched_lifter(tool_dir, upstream, timeout)
        builder = Builder(output, upstream, llvm, jobs, optimization, timeout, compiler=compiler)
        lift_dir = workspace / builder.cache.name / "lift"
        result = {key: row[key] for key in ("path", "entryRVA", "inputSHA256", "guestImageBytes", "ordinaryImportSlots")}
        result["workDirectory"] = lift_dir.relative_to(output).as_posix()
        state = builder.lift(source, row["inputSHA256"], lift_dir)
        if state["stubbed"]:
            raise ValueError("Patched lift reported stubbed functions")
        for name in ("rt.h", "rt_host.c"):
            if digest(library.parent / name) != state["sources"][name]:
                raise ValueError(f"Patched lift produced a different shared runtime ABI source for {name}")
        result.update({k: v for k, v in state.items() if k != "sources"})
        builder.runtime = library, runtime, state["sources"]["rt.h"]
        result["nativeConfiguration"] = builder.config
        builder.compile_lift(lift_dir, lift_dir.parent / "objects", dylib_name(row["path"]), result, lambda: None)
        write_json(workspace / "repaired-module.json", {
            "patchSHA256": digest(SWITCH_PATCH), "runtimeSHA256": observed["sha256"], "module": result,
        })
        print(f"{row['path']} linked, {result['library']['bytes']} bytes", flush=True)


def packaged_modules(output, report):
    for row in report["modules"]:
        path = repair_path(output, row) / "repaired-module.json"
        if row["stage"] != "linked" and path.is_file():
            repair = json.loads(path.read_text(encoding="utf-8"))
            candidate = repair["module"]
            if (repair["patchSHA256"] != digest(SWITCH_PATCH) or
                    repair["runtimeSHA256"] != report["runtime"]["sha256"] or
                    candidate["stage"] != "linked" or candidate["stubbed"] or
                    any(candidate[key] != row[key] for key in ("path", "inputSHA256", "entryRVA"))):
                raise ValueError("Patched module receipt differs from the batch")
            yield candidate
        else:
            yield row


@contextmanager
def workspace_lock(output):
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def build(root, output, entry, upstream, llvm, jobs, optimization, timeout, lift_only):
    inventory = output / f"inventory-{time.time_ns()}"
    analyze(root, inventory, entry)
    modules = [row for row in json.loads((inventory / "modules.json").read_text(
        encoding="utf-8")) if row["architecture"] == "x86-64"]
    if not 0 < len(modules) <= MAX_MODULES:
        raise ValueError(f"Expected 1–{MAX_MODULES} local x86-64 modules")
    graph = dependency_report(modules, entry)
    if graph["entry"] is None:
        raise ValueError("Select the main executable with --entry")
    names = Counter(dylib_name(row["path"]) for row in modules)
    builder = Builder(output, upstream, llvm, jobs, optimization, timeout)
    dispatch = (upstream / "crates/baremetal-hle/src/host_posix.rs").read_text(encoding="utf-8")
    upstream_names = set(re.findall(r'^\s*"([^"]+)"\s*=>', dispatch, re.MULTILINE))
    plan = readiness(modules, graph, upstream_names)
    report = {"schemaVersion": 1, "configuration": builder.config, "readiness": plan,
              "inventory": inventory.name, "modules": [], "runtime": None, "executionEnabled": False}
    started = time.monotonic()

    def checkpoint():
        report["runtime"] = builder.runtime[1] if builder.runtime else None
        report["elapsedSeconds"] = round(time.monotonic() - started, 3)
        write_json(output / "batch-report.json", report)

    for row in order_modules(modules, graph["entry"], graph):
        source = root.joinpath(*PureWindowsPath(row["path"]).parts).resolve()
        result = {
            "path": row["path"], "inputSHA256": row["sha256"],
            "guestImageBytes": row["imageSize"], "entryRVA": row["entryRVA"],
            "ordinaryImportSlots": len(row["imports"]), "stage": "discovered",
        }
        report["modules"].append(result)
        try:
            if not source.is_relative_to(root) or names[dylib_name(row["path"])] != 1:
                raise ValueError("Module path escapes input root or has a colliding install name")
            if row["imageSize"] > MAX_IMAGE or source.stat().st_size > MAX_IMAGE:
                raise ValueError("PE exceeds per-module input limit")
            builder.build_module(source, row, result, lift_only, checkpoint)
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            result["error"] = str(error)
        finally:
            checkpoint()
        print(f"{row['path']} {result['stage']}" + (f" — {result['error']}" if "error" in result else ""), flush=True)
    return all(not row.get("error") for row in report["modules"])


def package(generic, output, destination, startup_audit=None):
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Choose a fresh IPA path inside an existing private directory")
    report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
    runtime = report["runtime"]
    if not runtime or report["configuration"]["revision"] != aot.REVISION or report["executionEnabled"]:
        raise ValueError("A pinned inspection-only RT_MULTI build is required")
    previous_plan = report["readiness"]
    inventory = (output / report["inventory"] / "modules.json").resolve()
    if not inventory.is_relative_to(output):
        raise ValueError("Batch inventory leaves its build directory")
    original = {row["path"]: row for row in json.loads(inventory.read_text(encoding="utf-8"))}
    # Re-evaluate the exact cached inventory with the current provider table.
    # New compatibility adapters do not require another full-title lift.
    upstream_names = {
        slot["function"] for slots in previous_plan["imports"].values() for slot in slots
        if slot["classification"] == "upstream symbol candidate, integration unverified"
    }
    plan = readiness(list(original.values()),
                     {"entry": previous_plan["entry"], "truncated": previous_plan["graphTruncated"]},
                     upstream_names)
    reachable = set(plan["attachOrder"]) | {plan["entry"]}
    audit_modules = {}
    if startup_audit is not None:
        audit = json.loads(startup_audit.read_text(encoding="utf-8"))
        audit_modules = audit["modules"]
        if (audit["schemaVersion"] != 1 or audit["upstreamRevision"] != aot.REVISION or
                audit["entry"] != plan["entry"] or audit["dependencyGroups"] != plan["dependencyGroups"] or
                set(audit_modules) != {row["path"] for row in report["modules"]}):
            raise ValueError("Startup audit differs from the private batch")
    inputs = []

    def add(info, binary_path, *, is_runtime=False):
        binary = (output / binary_path).resolve()
        if not binary.is_relative_to(output):
            raise ValueError("Batch manifest binary leaves its build directory")
        observed = verify_library(binary, info["file"], runtime=is_runtime)
        if any(info[key] != value for key, value in observed.items()):
            raise ValueError(f"Batch binary does not match manifest for {info['file']}")
        inputs.append((f"{ios.APP}/Frameworks/{info['file']}", binary, observed))

    add(runtime, runtime["relativePath"], is_runtime=True)
    rows = []
    for row in packaged_modules(output, report):
        pe = original[row["path"]]
        if pe["sha256"] != row["inputSHA256"] or pe["entryRVA"] != row["entryRVA"]:
            raise ValueError("Module input identity disagrees with the batch inventory")
        packaged = row["stage"] == "linked" and row["stubbed"] == 0
        if packaged:
            if row["library"]["file"] != dylib_name(row["path"]):
                raise ValueError("Module and Mach-O names disagree")
            add(row["library"], row["relativePath"])
        rows.append({**{key: row.get(key) for key in ("path", "entryRVA", "stage", "lifted",
                                                     "stubbed", "ordinaryImportSlots", "inputSHA256")},
                     "file": row["library"]["file"] if packaged else None,
                     "localDependencies": plan["edges"][row["path"]],
                     "staticImportCandidates": dict(Counter(
                         slot["classification"] for slot in plan["imports"][row["path"]]
                     )),
                     "guestImageBytes": pe["imageSize"], "relocations": pe["relocations"],
                     "tls": pe["tls"], "delayImportsPresent": pe["delayImportsPresent"],
                     "exceptionDirectoryBytes": pe["exceptionDirectoryBytes"],
                     "startupReadiness": module_startup_plan(
                         pe, row["path"] in reachable, plan["imports"][row["path"]],
                         plan["edges"][row["path"]], packaged),
                     "initializationReady": False, "executionReady": False})
        if startup_audit is not None:
            audited = audit_modules[row["path"]]
            if audited["inputSHA256"] != pe["sha256"] or audited["linked"] != packaged:
                raise ValueError("Startup audit module identity differs from the batch")
            guards = audited.get("guardedSources")
            rows[-1]["startupAudit"] = {
                "tlsPlan": audited.get("tlsPlan"),
                "tlsError": audited.get("tlsPlanError"),
                "delaySlots": len(audited["delayImports"]),
                "delayError": audited.get("delayImportsError"),
                "stackReserve": audited["stackReserve"], "stackCommit": audited["stackCommit"],
                "guardedUnits": None if guards is None else {
                    "total": guards.get("totalUnits", 0), "transformed": guards.get("transformedUnits", 0),
                    "compiled": guards.get("compiledObjects", 0), "issues": len(guards["errors"]),
                },
                "services": audited["services"],
            }
    if len(inputs) < 2:
        raise ValueError("No complete lifted module is available for inspection")
    manifest = {
        "schemaVersion": 1, "executionEnabled": False,
        "upstreamRevision": aot.REVISION, "modules": rows,
        "binaries": [info for _, _, info in inputs],
        "runtimeABI": {"mode": "RT_MULTI", "library": RUNTIME, "unitExport": "_rt_unit",
                       "liveRegistrationVerified": False},
        "startup": {key: value for key, value in plan.items() if key not in {"imports", "edges"}},
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8") + b"\n"
    if len(manifest_bytes) > 1024 * 1024:
        raise ValueError("Embedded title manifest exceeds its limit")
    manifest_path = f"{ios.APP}/{MANIFEST}"
    names = [name.casefold() for name, _, _ in inputs] + [manifest_path.casefold()]
    if len(set(names)) != len(names):
        raise ValueError("Case-colliding embedded module names")
    pending = destination.with_suffix(".pending.ipa")
    if pending.exists():
        raise ValueError("Choose a fresh output name or remove the interrupted temporary package")
    try:
        with zipfile.ZipFile(generic) as original:
            entries = ios.zip_entries(original)
            executable = ios.validate_app(original, entries)
            if MARKER not in executable:
                raise ValueError("Use the generic IPA with the full-title preparation diagnostic")
            if startup_audit is not None and STARTUP_MARKER not in executable:
                raise ValueError("Use the generic IPA with the combined startup diagnostic")
            occupied = {name.casefold() for name in entries}
            if occupied.intersection(names):
                raise ValueError("This IPA already contains a batch manifest or conflicting library")
            with zipfile.ZipFile(pending, "x", compression=zipfile.ZIP_DEFLATED) as result:
                for info in original.infolist():
                    if info.is_dir():
                        result.writestr(info, b"")
                    else:
                        with original.open(info) as source, result.open(info, "w") as target:
                            shutil.copyfileobj(source, target)
                for name, binary, _ in inputs:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = 0o100755 << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with binary.open("rb") as source, result.open(info, "w") as target:
                        shutil.copyfileobj(source, target)
                result.writestr(manifest_path, manifest_bytes)
        with zipfile.ZipFile(pending) as result:
            entries = ios.zip_entries(result)
            if ios.validate_app(result, entries) != executable or result.testzip():
                raise ValueError("Repacked IPA failed executable or CRC validation")
            for name, _, info in inputs:
                checksum = hashlib.sha256()
                with result.open(name) as stream:
                    for data in iter(lambda: stream.read(1024 * 1024), b""):
                        checksum.update(data)
                if checksum.hexdigest() != info["sha256"]:
                    raise ValueError(f"Unexpected repacked bytes in {name}")
        pending.rename(destination)
    finally:
        pending.unlink(missing_ok=True)
    print(f"Packaged {len(inputs) - 1} inspection modules and one shared runtime at {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compile_parser = commands.add_parser("build")
    compile_parser.add_argument("root", type=Path)
    compile_parser.add_argument("output", type=Path)
    compile_parser.add_argument("--entry", required=True)
    compile_parser.add_argument("--lift-only", action="store_true")
    cached_parser = commands.add_parser("recompile-cached")
    cached_parser.add_argument("output", type=Path)
    cached_parser.add_argument("--module", required=True)
    repair_parser = commands.add_parser("repair-module")
    repair_parser.add_argument("root", type=Path)
    repair_parser.add_argument("output", type=Path)
    repair_parser.add_argument("--module", required=True)
    for build_parser in (compile_parser, cached_parser, repair_parser):
        build_parser.add_argument("--jobs", type=int, default=2)
        build_parser.add_argument("--optimization", choices=("0", "1", "2", "z"), default="2")
        build_parser.add_argument("--tool-timeout", type=int, default=1200)
        build_parser.add_argument("--upstream", type=Path,
                                  default=os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM))
        build_parser.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    package_parser = commands.add_parser("package")
    for arg in ("generic", "output", "destination"):
        package_parser.add_argument(arg, type=Path)
    package_parser.add_argument("--startup-audit", type=Path)
    args = parser.parse_args()
    try:
        output = private(args.output)
        if args.command == "package":
            with workspace_lock(output):
                package(args.generic.resolve(), output, private(args.destination),
                        private(args.startup_audit) if args.startup_audit else None)
        else:
            if not 1 <= args.jobs <= 16 or args.tool_timeout < 1:
                raise ValueError("Use 1–16 compiler jobs and a positive tool timeout")
            if args.command == "recompile-cached":
                with workspace_lock(output):
                    recompile_cached(output, args.module, args.upstream.resolve(), args.llvm_bin,
                                     args.jobs, args.optimization, args.tool_timeout)
                return 0
            root = args.root.resolve()
            if root == output or root in output.parents or output in root.parents:
                raise ValueError("Keep the title and build directories separate")
            if args.command == "repair-module":
                repair_module(root, output, args.module, args.upstream.resolve(), args.llvm_bin,
                              args.jobs, args.optimization, args.tool_timeout)
                return 0
            with workspace_lock(output):
                if not build(root, output, args.entry, args.upstream.resolve(), args.llvm_bin,
                             args.jobs, args.optimization, args.tool_timeout, args.lift_only):
                    return 1
    except (ValueError, OSError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        parser.exit(1, f"Full-title AOT: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
