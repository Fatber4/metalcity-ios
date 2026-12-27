"""Prepare local PE images with one pinned RT_MULTI runtime. Never run guest code."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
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
from title_import_resolver import ImportResolver
from title_inspection import binding_for

PRIVATE = aot.ROOT / "build/title-full"
MARKER = b"MetalCity full title preparation v1"
MANIFEST = "MetalCityFullTitle.json"
RUNTIME = "librt.dylib"
MAX_BINARY = 1024 * 1024 * 1024
MAX_IMAGE = 512 * 1024 * 1024
# The pinned rt_host.c has a fixed 32-image registry.
MAX_MODULES = 32


def private(path):
    path = path.resolve()
    if not path.is_relative_to(PRIVATE.resolve()):
        raise ValueError(f"Store private title artifacts under {PRIVATE}")
    return path


def write_json(path, value):
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def run(command, log, timeout, *, env=None):
    start = time.monotonic()
    with log.open("wb") as stream:
        result = subprocess.run([os.fspath(arg) for arg in command], stdout=stream,
                                stderr=subprocess.STDOUT, timeout=timeout, env=env)
    if result.returncode:
        raise ValueError(f"{Path(command[0]).name} exit {result.returncode}. See {log.name}.")
    return round(time.monotonic() - start, 3)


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

    attach_order, active, finished, cycles = [], set(), set(), set()

    def visit(path):
        if path in active:
            cycles.add(path)
        if path in finished or path in active:
            return
        active.add(path)
        for target in edges[path]:
            visit(target)
        active.remove(path)
        finished.add(path)
        if path != graph["entry"]:
            attach_order.append(path)

    visit(graph["entry"])
    reachable = sorted(finished)
    unique = {(slot["module"].casefold(), slot["function"])
              for path in reachable for slot in imports[path]}
    counts = Counter(slot["classification"] for path in reachable for slot in imports[path])
    return {
        "entry": graph["entry"], "entryRVA": by_path[graph["entry"]]["entryRVA"],
        "reachableCount": len(reachable), "graphTruncated": graph["truncated"],
        "attachOrder": attach_order, "cycles": sorted(cycles),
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


class Builder:
    def __init__(self, output, upstream, llvm, jobs, optimization, timeout):
        self.output, self.upstream = output, upstream
        self.jobs, self.timeout = jobs, timeout
        self.clang, self.linker, self.objdump, versions = ios.get_toolchain(llvm)
        cargo = Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve()
        self.compiler = aot.prepare_recompiler(upstream, cargo)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.upper().startswith("BAREMETAL_")}
        self.env["BAREMETAL_LIFT_JOBS"] = str(jobs)
        self.flags = [f"--target={ios.TARGET}", f"-O{optimization}", "-ffp-contract=off",
                      "-mcpu=apple-m1", "-DRT_TSO", "-DRT_NEON_HELPERS", "-isysroot",
                      str(upstream / "tools/ios/sysroot")]
        self.config = {
            "schemaVersion": 1, "revision": aot.REVISION, "rust": aot.RUST, "llvm": versions,
            "toolSHA256": {tool.name: digest(tool) for tool in (
                self.compiler, self.clang, self.linker, self.objdump
            )},
            "flags": self.flags, "liftUnitFunctions": 2000, "inputPolicy": "original-pe",
        }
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
                return obj, record["seconds"], record["textBytes"]
        pending = obj.with_suffix(".pending.o")
        seconds = run([self.clang, *self.flags, *(["-DRT_MULTI"] if host else []),
                       "-c", source, "-o", pending], obj.with_suffix(".log"), self.timeout)
        pending.replace(obj)
        text_bytes = self.text_bytes(obj)
        write_json(stamp, {"inputs": inputs, "sha256": digest(obj), "seconds": seconds,
                           "textBytes": text_bytes})
        return obj, seconds, text_bytes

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
            obj, seconds, _ = self.compile(host / "rt_host.c", host, host=True)
            runtime, info, link_seconds = self.link([obj], host, RUNTIME)
            self.runtime = (runtime, dict(info, relativePath=runtime.relative_to(self.output).as_posix(),
                                          compileSeconds=seconds, linkSeconds=link_seconds), header_hash)
        runtime, _, runtime_header = self.runtime
        if runtime_header != header_hash:
            raise ValueError("Generated rt.h differs from the shared runtime ABI")
        sources = sorted(work.glob("tu_*.c")) + [work / "table.c", work / "rt_unit.c"]
        objects = work / "objects"
        objects.mkdir(exist_ok=True)
        compiled = []
        text_bytes = 0
        with ThreadPoolExecutor(max_workers=self.jobs) as pool:
            try:
                for obj, seconds, size in pool.map(lambda source_file: self.compile(source_file, objects), sources):
                    compiled.append((obj, seconds))
                    text_bytes += size
                    if text_bytes > MAX_BINARY:
                        result.update(compiledUnits=len(compiled), nativeTextBytes=text_bytes)
                        raise ValueError("Native text exceeds the 1 GiB package limit. Rerun with compiler optimization.")
            except BaseException:
                # Preserve completed receipts and stop scheduling untouched units.
                pool.shutdown(wait=True, cancel_futures=True)
                raise
        result.update(stage="compiled", compiledUnits=len(compiled), nativeTextBytes=text_bytes,
                      compileSeconds=round(sum(seconds for _, seconds in compiled), 3),
                      objectBytes=sum(path.stat().st_size for path, _ in compiled))
        checkpoint()
        library, info, seconds = self.link([path for path, _ in compiled], objects, name, runtime=runtime)
        result.update(stage="linked", library=info, linkSeconds=seconds,
                      relativePath=library.relative_to(self.output).as_posix())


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


def package(generic, output, destination):
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Choose a fresh IPA path inside an existing private directory")
    report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
    runtime = report["runtime"]
    if not runtime or report["configuration"]["revision"] != aot.REVISION or report["executionEnabled"]:
        raise ValueError("A pinned inspection-only RT_MULTI build is required")
    plan = report["readiness"]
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
    for row in report["modules"]:
        packaged = row["stage"] == "linked" and row["stubbed"] == 0
        if packaged:
            if row["library"]["file"] != dylib_name(row["path"]):
                raise ValueError("Module and Mach-O names disagree")
            add(row["library"], row["relativePath"])
        rows.append({**{key: row.get(key) for key in ("path", "entryRVA", "stage", "lifted",
                                                     "stubbed", "ordinaryImportSlots", "inputSHA256")},
                     "file": row["library"]["file"] if packaged else None})
    if len(inputs) < 2:
        raise ValueError("No complete lifted module is available for inspection")
    manifest = {
        "schemaVersion": 1, "executionEnabled": False,
        "upstreamRevision": aot.REVISION, "modules": rows,
        "binaries": [info for _, _, info in inputs],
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
    for arg in ("root", "output"):
        compile_parser.add_argument(arg, type=Path)
    compile_parser.add_argument("--entry", required=True)
    compile_parser.add_argument("--jobs", type=int, default=2)
    compile_parser.add_argument("--optimization", choices=("0", "1", "2", "z"), default="2")
    compile_parser.add_argument("--tool-timeout", type=int, default=1200)
    compile_parser.add_argument("--lift-only", action="store_true")
    compile_parser.add_argument("--upstream", type=Path,
                                default=os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM))
    compile_parser.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    package_parser = commands.add_parser("package")
    for arg in ("generic", "output", "destination"):
        package_parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    try:
        output = private(args.output)
        if args.command == "package":
            with workspace_lock(output):
                package(args.generic.resolve(), output, private(args.destination))
        else:
            root = args.root.resolve()
            if not 1 <= args.jobs <= 16 or args.tool_timeout < 1:
                raise ValueError("Use 1–16 compiler jobs and a positive tool timeout")
            if root == output or root in output.parents or output in root.parents:
                raise ValueError("Keep the title and build directories separate")
            with workspace_lock(output):
                if not build(root, output, args.entry, args.upstream.resolve(), args.llvm_bin,
                             args.jobs, args.optimization, args.tool_timeout, args.lift_only):
                    return 1
    except (ValueError, OSError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        parser.exit(1, f"Full-title AOT: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
