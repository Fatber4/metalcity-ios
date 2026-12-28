#!/usr/bin/env python3
"""Run a bounded static AOT experiment on one local AMD64 PE module."""

import argparse
from collections import Counter
import ctypes
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
import time
import uuid

from analyze_title import PE
import aot_fixture as aot
import ios_toolchain as ios
from title_import_resolver import ImportResolver


OUTPUT = aot.ROOT / "build" / "title-aot"
MAX_IMAGE = 8 * 1024 * 1024
MAX_CODE = 256 * 1024
MAX_FUNCTIONS = 2048
MAX_GENERATED = 32 * 1024 * 1024
INSTALL_NAME = "@rpath/MetalCityTitleAnalysis.dylib"
# Native dependencies observed in the pinned standalone runtime and its diagnostic.
# Guest symbols and any additional dependencies require review or an iPhoneOS SDK.
HOST_SYMBOLS = frozenset("""
    ___error ___stack_chk_fail ___stack_chk_guard ___stderrp __setjmp
    __tlv_bootstrap _abort _bzero _calloc _clock_gettime_nsec_np _dladdr
    _dlsym _fprintf _fwrite _getenv _longjmp _malloc _memcpy _memset _mmap
    _nanosleep _pthread_mutex_lock _pthread_mutex_unlock _pthread_threadid_np
    _sigaction _strdup _strtoull
""".split())
STAGES = ("discovery", "decode", "coverage", "unsupported", "staticChecks",
          "lift", "compile", "link", "inspect")


def module_facts(module, resolver):
    executable = [section for section in module["sections"] if section["flags"] & 0x20000000]
    bindings = [dict(item, resolution=resolver.resolve(item["module"], item["function"]))
                for item in module["imports"]]
    statuses = Counter(item["resolution"]["status"] for item in bindings)
    estimated = module["exceptionDirectoryBytes"] // 12
    writable_code = any(section["flags"] & 0x80000000 for section in executable)
    code = sum(max(section["rawSize"], section["virtualSize"]) for section in executable)
    facts = dict(path=module["path"], imageBytes=module["imageSize"], executableSections=executable,
                 executableBytes=code, estimatedUnwindEntries=estimated, importSlots=len(bindings),
                 importedModules=len({item["module"].casefold() for item in bindings}),
                 localExportCandidates=statuses["local export candidate"], exportCount=len(module["exports"]),
                 importsByStatus=dict(statuses), tls=module["tls"], relocations=module["relocations"],
                 exceptionBytes=module["exceptionDirectoryBytes"], iatBytes=module["iatDirectoryBytes"],
                 entryRVA=module["entryRVA"], delayImportsPresent=module["delayImportsPresent"])
    fits = (module["architecture"] == "x86-64" and 0 < facts["imageBytes"] <= MAX_IMAGE
            and 0 < code <= MAX_CODE and estimated <= MAX_FUNCTIONS and not writable_code)
    facts["fitsBudget"] = fits
    return facts, bindings


def select_module(modules, graph, requested=None):
    reachable = {item["path"]: item["depth"] for item in graph["modules"]}
    resolver = ImportResolver(modules)
    candidates = []
    for module in modules:
        if module["path"] not in reachable:
            continue
        facts, bindings = module_facts(module, resolver)
        facts["dependencyDepth"] = reachable[module["path"]]
        candidates.append((module, facts, bindings))

    def rank(candidate):
        _, facts, _ = candidate
        return (not facts["fitsBudget"], facts["tls"], facts["delayImportsPresent"],
                facts["executableBytes"], facts["estimatedUnwindEntries"],
                facts["importSlots"] - facts["localExportCandidates"],
                facts["importedModules"], facts["relocations"].get("10", 0),
                facts["dependencyDepth"], facts["path"])

    candidates.sort(key=rank)
    eligible = [row for row in candidates if row[1]["fitsBudget"]]
    if requested:
        eligible = [row for row in eligible if PureWindowsPath(row[0]["path"]) == PureWindowsPath(requested)]
    if not eligible:
        raise ValueError("No matching reachable module fits the AOT experiment budget")
    selected, facts, bindings = eligible[0]
    return selected, facts, bindings, [row[1] for row in candidates]


def peak_working_set(process):
    if os.name != "nt":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong),
                    ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7)]

    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    query = ctypes.windll.psapi.GetProcessMemoryInfo
    if query(ctypes.c_void_p(int(process._handle)), ctypes.byref(counters), counters.size):
        return counters.peak
    return None


class Experiment:
    def __init__(self, output, timeout):
        self.output = output
        self.report = {"schemaVersion": 1, "stages": {name: {"status": "not-run"} for name in STAGES},
                       "runtimeVerified": False, "upstreamRevision": aot.REVISION,
                       "limits": {"wallSeconds": timeout, "imageBytes": MAX_IMAGE,
                                  "executableBytes": MAX_CODE, "functions": MAX_FUNCTIONS,
                                  "generatedBytes": MAX_GENERATED, "liftWorkers": 2}}
        self.deadline = time.monotonic() + timeout
        self.env = {key: value for key, value in os.environ.items()
                    if not key.upper().startswith("BAREMETAL_LIFT_")}
        self.env["BAREMETAL_LIFT_JOBS"] = "2"

    def save(self):
        target = self.output / "report.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.report, indent=2) + "\n", encoding="utf-8")
        temporary.replace(target)

    def command(self, stage, label, arguments):
        record = self.report["stages"][stage]
        log = self.output / f"{label}.log"
        command = {"log": log.name}
        record.setdefault("commands", []).append(command)
        record["status"] = "failed"
        start = time.monotonic()
        remaining = self.deadline - start
        if remaining <= 0:
            raise ValueError(f"{stage} exceeded the experiment deadline")
        with log.open("wb") as stream:
            process = subprocess.Popen(arguments, env=self.env, stdout=stream, stderr=subprocess.STDOUT)
            try:
                process.wait(timeout=remaining)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                process.kill()
                process.wait()
                raise
            finally:
                command.update(wallSeconds=round(time.monotonic() - start, 4),
                               peakWorkingSetBytes=peak_working_set(process), exitCode=process.returncode)
        if process.returncode:
            raise ValueError(f"{stage} exited with code {process.returncode}. See {log.name}.")
        return log

    def passed(self, stage, **details):
        self.report["stages"][stage].update(status="passed", **details)


def check_input(path, inventory):
    size = path.stat().st_size
    if not 0 < size <= MAX_IMAGE:
        raise ValueError("PE file exceeds the input byte budget")
    with path.open("rb") as stream:
        data = stream.read(MAX_IMAGE + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != inventory["sha256"]:
        raise ValueError("PE changed since inventory. Regenerate the dependency reports.")
    return data, PE(BytesIO(data), len(data)).inventory()


def native_undefined(log, exports=(b"_rt_unit",), extra_host_symbols=()):
    defined, undefined = set(), set()
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if not re.match(r"^[0-9a-fA-F]{16}\s", line):
            continue
        symbol = line.split()[-1]
        (undefined if "*UND*" in line else defined).add(symbol)
    if any(symbol.decode() not in defined for symbol in exports):
        raise ValueError("Object symbols did not include the expected exports")
    external = undefined - defined
    unknown = external - HOST_SYMBOLS - set(extra_host_symbols)
    if unknown:
        raise ValueError(f"Unverified native symbols in SDK-free mode: {', '.join(sorted(unknown))}")
    return external


def compile_and_link(experiment, sources, scratch, upstream, llvm_bin, sdk_root,
                     *, install_name=INSTALL_NAME, exports=(b"_rt_unit",), extra_host_symbols=(),
                     instrumented_sources=(), native_archives=(), archive_providers=(),
                     archive_host_symbols=(), maximum_library=ios.MAX_LIBRARY):
    stage = experiment.report["stages"]["compile"]
    stage["status"] = "failed"
    clang, linker, objdump, versions = ios.get_toolchain(llvm_bin)
    experiment.report["llvm"] = versions
    sdk = sdk_root or upstream / "tools/ios/sysroot"
    objects = []
    for source in sources:
        obj = source.with_suffix(".o")
        # Upstream's multi-image host leaves IMG ownership to each generated rt_unit.c.
        host_flags = ["-DRT_MULTI"] if source.name == "rt_host.c" else []
        if source in instrumented_sources:
            host_flags.append("-fsanitize-coverage=trace-pc,bb,no-prune")
        experiment.command("compile", f"compile-{source.stem}", [
            clang, f"--target={ios.TARGET}", "-O2", "-ffp-contract=off", "-DRT_TSO",
            "-DRT_NEON_HELPERS", *host_flags, "-isysroot", sdk, "-c", source, "-o", obj,
        ])
        objects.append(obj)
    experiment.passed("compile", objectBytes=sum(obj.stat().st_size for obj in objects))
    experiment.report["stages"]["link"]["status"] = "failed"
    version, flags, sdk_source = ios.sdk_inputs(sdk_root)
    if sdk_root is None:
        symbols = native_undefined(experiment.command("link", "host-symbols", [objdump, "--syms", *objects]),
                                   exports, (*extra_host_symbols, *archive_providers))
        symbols = (symbols - set(archive_providers)) | set(archive_host_symbols)
        symbol_file = scratch / "system-symbols.txt"
        symbol_file.write_text("\n".join(sorted(symbols)), encoding="utf-8")
        stubs = scratch / "interfaces"
        experiment.command("link", "host-interfaces", [
            sys.executable, upstream / "tools/ios/link_stubs.py", "--out", stubs, symbol_file,
        ])
        flags = [stubs / "libSystem.tbd"]
        sdk_source = "BareMetalVI-iOS sysroot and bounded libSystem interface"
    library = scratch / "analysis.dylib"
    experiment.command("link", "link", [
        linker, "-dylib", "-arch", "arm64", "-platform_version", "ios", "17.0", version,
        "-install_name", install_name, *(arg for symbol in exports for arg in ("-exported_symbol", symbol.decode())),
        "-undefined", "error", *(["-dead_strip"] if native_archives else []),
        "-no_adhoc_codesign", "-o", library, *objects, *native_archives, *flags,
    ])
    experiment.passed("link", sdkSource=sdk_source, libraryBytes=library.stat().st_size)
    experiment.report["stages"]["inspect"]["status"] = "failed"
    metadata = ios.inspect_macho(ios.read_library(library, maximum_library), expected_install_name=install_name,
                                 required_exports=exports)
    experiment.command("inspect", "macho", [objdump, "--macho", "--private-headers", "--exports-trie", library])
    library.replace(experiment.output / library.name)
    experiment.passed("inspect", **metadata)


def run(experiment, image, inventory, recompiler, upstream, llvm_bin, sdk_root, *, inspection_adapter=None):
    scratch = experiment.output / "intermediates"
    try:
        data, current = check_input(image, inventory)
        experiment.report["inputFileBytes"] = len(data)
        # The digest ties the selected module to the inventory. Check the actual PE bounds too.
        facts, _ = module_facts(dict(current, path=inventory["path"]), ImportResolver([]))
        if not facts["fitsBudget"]:
            raise ValueError("Current PE exceeds the AOT budget")
        scratch.mkdir()
        image = scratch / "input.pe"
        image.write_bytes(data)
        for stage, operation in (("discovery", "funcs"), ("decode", "analyze"), ("coverage", "coverage"),
                                 ("unsupported", "unsupported"), ("staticChecks", "check")):
            log = experiment.command(stage, operation, [recompiler, operation, image])
            details = {}
            if stage == "discovery":
                lines = log.read_text(encoding="utf-8").splitlines()
                if not 0 < len(lines) <= MAX_FUNCTIONS or any(not re.fullmatch("0x[0-9a-f]+", line) for line in lines):
                    raise ValueError("Unexpected or over-budget upstream function discovery")
                details = {"functionCount": len(lines)}
            if stage == "coverage":
                match = re.search(r"functions (\d+) +fully lifted (\d+)", log.read_text(encoding="utf-8"))
                if not match:
                    raise ValueError("Unrecognized upstream coverage report")
                details = {"functionCount": int(match[1]), "lowerableCount": int(match[2])}
            if stage == "decode":
                analysis = log.read_text(encoding="utf-8")
                entries = re.search(r"functions \(\.pdata entries\): (\d+)", analysis)
                instructions = re.search(r"^instructions: (\d+)", analysis, re.MULTILINE)
                failures = re.search(r"functions with a decode failure: (\d+)", analysis)
                if not all((entries, instructions, failures)):
                    raise ValueError("Unrecognized upstream decode report")
                details = {"unwindEntryCount": int(entries[1]), "instructionCount": int(instructions[1]),
                           "decodeFailedFunctionCount": int(failures[1])}
            experiment.passed(stage, **details)
        lift_log = experiment.command("lift", "lift", [recompiler, "lift-split", image, scratch, "64"])
        match = re.search(r"(\d+) functions, (\d+) lifted, (\d+) stubbed, (\d+) units",
                          lift_log.read_text(encoding="utf-8"))
        count = experiment.report["stages"]["discovery"]["functionCount"]
        units = sorted(scratch.glob("tu_*.c"))
        if not match or tuple(map(int, match.groups())) != (count, count, 0, len(units)) or not units:
            raise ValueError("No complete stub-free lift matching upstream discovery")
        sources = [*units, *(scratch / name for name in ("table.c", "rt_unit.c", "rt_host.c"))]
        generated = sum(path.stat().st_size for path in [*sources, scratch / "rt.h"])
        if not 0 < generated <= MAX_GENERATED:
            raise ValueError("Generated source exceeds the AOT budget")
        experiment.passed("lift", functionCount=count, stubCount=0, generatedBytes=generated)
        link_options = inspection_adapter(scratch, data, current) if inspection_adapter else {}
        sources.extend(link_options.pop("additional_sources", ()))
        compile_and_link(experiment, sources, scratch, upstream, llvm_bin, sdk_root, **link_options)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        experiment.report["error"] = str(error)
        return False
    except KeyboardInterrupt:
        experiment.report["error"] = "Cancelled by user"
        return False
    finally:
        try:
            if scratch.exists():
                shutil.rmtree(scratch)
        finally:
            experiment.save()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-directory", required=True, type=Path)
    parser.add_argument("--inventory", required=True, type=Path, help="directory with modules.json and dependency-report.json")
    parser.add_argument("--module", help="override automatic selection with a reachable relative PE path")
    parser.add_argument("--timeout", type=int, default=120, help="seconds for the experiment after compiler preparation")
    parser.add_argument("--upstream", type=Path, default=Path(os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM)))
    parser.add_argument("--cargo-target", type=Path, default=None)
    parser.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    parser.add_argument("--sdk-root", type=Path, default=os.environ.get("METALCITY_IPHONEOS_SDK"))
    args = parser.parse_args()
    if not 1 <= args.timeout <= 600:
        parser.error("--timeout must be between 1 and 600 seconds")
    try:
        modules = json.loads((args.inventory / "modules.json").read_text(encoding="utf-8"))
        graph = json.loads((args.inventory / "dependency-report.json").read_text(encoding="utf-8"))
        selected, facts, bindings, candidates = select_module(modules, graph, args.module)
        game = args.game_directory.resolve(strict=True)
        image = game.joinpath(*PureWindowsPath(selected["path"]).parts).resolve(strict=True)
        if not image.is_relative_to(game) or not image.is_file():
            raise ValueError("Selected input must be a file inside the game directory")
        root = OUTPUT.resolve()
        if not root.is_relative_to(aot.ROOT) or root.relative_to(aot.ROOT).parts[0] != "build":
            raise ValueError("Report directory must remain in the repository's ignored build folder")
        output = root / uuid.uuid4().hex
        output.mkdir(parents=True, exist_ok=False)
        experiment = Experiment(output, args.timeout)
        experiment.report.update(
            selected=facts, candidates=candidates, imports=bindings, inputSHA256=selected["sha256"],
            selection="explicit selection" if args.module else
            "Reachable PE budget, then TLS and delay-load absence, code size, unwind estimate, imports, relocations and depth.",
            scope="Whole upstream-discovered function set of one original local PE. No title patches or known-stub allowlist.",
            runtimeRequirements=[
                "Register the rebased guest image and apply supported base relocations.",
                "Bind typed imports and indirect targets. Static export matches carry no runtime approval.",
                "Establish guest thread state, TLS where present, and dependency initialization order.",
                "Validate guest unwind and exception semantics before signed initialization.",
            ],
        )
        try:
            target = args.cargo_target or Path(os.environ.get("CARGO_TARGET_DIR", aot.ROOT / "build/title-aot-cargo"))
            start = time.monotonic()
            compiler = aot.prepare_recompiler(args.upstream.resolve(), target.resolve())
            experiment.report["compilerPreparationSeconds"] = round(time.monotonic() - start, 4)
            experiment.report["compilerSHA256"] = aot.digest(compiler)
        except (OSError, ValueError) as error:
            experiment.report["error"] = str(error)
            experiment.save()
            raise
        else:
            experiment.deadline = time.monotonic() + args.timeout
            success = run(experiment, image, selected, compiler, args.upstream.resolve(), args.llvm_bin, args.sdk_root)
        finally:
            print(f"Private report: {output / 'report.json'}")
        if not success:
            raise ValueError(experiment.report["error"])
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Title AOT: {error}\n")


if __name__ == "__main__":
    main()
