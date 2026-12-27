"""Build the project-owned execution-boundary fixture and assemble its local IPA."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from analyze_title import inspect_module
import aot_fixture as aot
import ios_toolchain as ios
from title_aot import Experiment, compile_and_link
import title_inspection

FRAMEWORK = "MetalCityTitleBoundary"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_title_boundary_run",)
FIXTURE = "metalcity-lifted-execution-boundary-v1"
APP_MARKER = b"MetalCity controlled DLL initialization v1"
INSTRUMENTATION = "-fsanitize-coverage=trace-pc,bb,no-prune"
IMPORTS = {
    "api-ms-win-core-processthreads-l1-1-0.dll": ("TerminateProcess",),
    "api-ms-win-crt-runtime-l1-1-0.dll": ("abort", "terminate"),
    "metalcity_boundary.dll": ("nested_guest",),
}


def windows_oracle(library):
    class Case(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint32) for name in ("outcome", "status", "checks", "imports")]

    class Report(ctypes.Structure):
        _fields_ = [("cases", Case * 8)] + [
            (name, ctypes.c_uint32) for name in ("passed", "liveAllocations", "liveHandles", "reserved")
        ]

    run = ctypes.WinDLL(str(library)).metalcity_title_boundary_run
    run.argtypes, run.restype = [ctypes.POINTER(Report)], ctypes.c_int32
    expected = [(1, 41, 0), (2, 0, 0), (3, 0, 0), (4, 42, 2),
                (5, 3, 1), (6, 3, 1), (2, 0, 1), (1, 41, 0)]
    for _ in range(2):
        report = Report()
        status = run(ctypes.byref(report))
        observed = [(case.outcome, case.status, case.imports) for case in report.cases]
        if (status or report.passed != 8 or report.liveAllocations or report.liveHandles
                or observed != expected or any(case.checks == 0 for case in report.cases)):
            raise ValueError(f"Synthetic Windows boundary mismatch, status {status}, cases {observed}")
    print("Windows lifted guest: 8/8 twice, clean teardown")


def build(output, upstream, llvm):
    if os.name != "nt":
        raise ValueError("Build this fixture in the Windows AOT environment")
    output.mkdir(parents=True, exist_ok=False)
    compiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
    clang, _, objdump, _ = ios.get_toolchain(llvm)
    coff = ios.find_tool("lld-link", llvm)
    experiment = Experiment(output, 120)
    with tempfile.TemporaryDirectory(prefix="boundary-", dir=output) as temp:
        scratch = Path(temp)
        obj, guest = scratch / "guest.obj", scratch / "guest.dll"
        libraries = []
        for module, names in IMPORTS.items():
            definition, library = scratch / (module + ".def"), scratch / (module + ".lib")
            definition.write_text(f"LIBRARY {module}\nEXPORTS\n" + "\n".join(names) + "\n", encoding="ascii")
            ios.run_tool([coff, "/lib", "/machine:x64", f"/def:{definition}", f"/out:{library}"])
            libraries.append(library)
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                      ios.FIXTURES / "title_boundary_guest.s", "-o", obj])
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/export:boundary_guest",
                      f"/out:{guest}", obj, *libraries])
        meta = inspect_module(guest, guest.name)
        if {(row["module"].lower(), row["function"]) for row in meta["imports"]} != {
            (module, function) for module, names in IMPORTS.items() for function in names
        } or meta["relocations"]:
            raise ValueError("Unexpected synthetic PE import or relocation metadata")
        defines = {"BOUNDARY_IMAGE_BYTES": meta["imageSize"], "BOUNDARY_ENTRY": meta["exports"][0]["rva"]}
        defines.update({f"BOUNDARY_{row['function'].upper()}_IAT": row["iatRVA"] for row in meta["imports"]})
        (scratch / "title_boundary_image.h").write_text(
            "".join(f"#define {key} {value}u\n" for key, value in defines.items()), encoding="ascii")
        for name in ("title_boundary_scope.h", "title_boundary_probe.c", "title_win64_varargs.h"):
            shutil.copyfile(ios.FIXTURES / name, scratch / name)
        shutil.copyfile(aot.ROOT / "SSDProbe/Sources/TitleBoundaryABI.h", scratch / "TitleBoundaryABI.h")
        lift_log = experiment.command("lift", "lift-boundary", [compiler, "lift-split", guest, scratch, "64"])
        if "2 functions, 2 lifted, 0 stubbed" not in lift_log.read_text(encoding="utf-8"):
            raise ValueError("Expected complete lift of both project fixture functions")
        units = sorted(scratch.glob("tu_*.c"))
        common = [*units, scratch / "table.c", scratch / "rt_unit.c"]
        win_objects = []
        for source in [*common, scratch / "title_boundary_probe.c"]:
            win_obj = source.with_suffix(".obj")
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-O2",
                          *([INSTRUMENTATION, "-fno-sanitize-link-runtime"] if source in units else []),
                          "-c", source, "-o", win_obj])
            win_objects.append(win_obj)
        native = scratch / "boundary-host.dll"
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib:clang_rt.ubsan_standalone.lib",
                      f"/out:{native}", *win_objects, "msvcrt.lib", "vcruntime.lib", "ucrt.lib"])
        oracle = subprocess.run([sys.executable, __file__, "_windows_fixture", native],
                                capture_output=True, timeout=10)
        (output / "windows-boundary.log").write_bytes(oracle.stdout + oracle.stderr)
        if oracle.returncode:
            raise ValueError("Windows lifted supervisor failed. See windows-boundary.log")
        host = scratch / "rt_host.c"
        with host.open("ab") as stream:
            stream.write(b"\n" + (scratch / "title_boundary_probe.c").read_bytes())
        try:
            compile_and_link(
                experiment, [*common, host], scratch, upstream, llvm, None,
                install_name=INSTALL_NAME, exports=EXPORTS, instrumented_sources=units,
                extra_host_symbols=("_free", "__longjmp"),
            )
            for unit in units:
                listing = ios.run_tool([objdump, "--reloc", unit.with_suffix(".o")])
                if "___sanitizer_cov_trace_pc" not in listing:
                    raise ValueError(f"ARM64 unit lacks the execution budget hook: {unit.name}")
        finally:
            experiment.save()
    library = output / "analysis.dylib"
    ios.inspect_macho(ios.read_library(library), expected_install_name=INSTALL_NAME,
                      required_exports=EXPORTS, forbid_initializers=True)
    manifest = dict(fixture=FIXTURE, abiVersion=1, upstreamRevision=aot.REVISION, windowsPassed=8,
                    librarySHA256=aot.digest(library), libraryBytes=library.stat().st_size)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def package(generic, pair, boundary, output):
    if not output.resolve().is_relative_to((aot.ROOT / "build/title-inspection").resolve()):
        raise ValueError("Keep the private IPA under build/title-inspection")
    manifest = json.loads((boundary / "manifest.json").read_text(encoding="utf-8"))
    if any(manifest.get(key) != value for key, value in {
        "fixture": FIXTURE, "abiVersion": 1, "upstreamRevision": aot.REVISION, "windowsPassed": 8,
    }.items()):
        raise ValueError("Boundary provenance mismatch")
    library = boundary / "analysis.dylib"
    ios.inspect_macho(ios.read_library(library), expected_install_name=INSTALL_NAME,
                      required_exports=EXPORTS, forbid_initializers=True)
    with tempfile.TemporaryDirectory(prefix="boundary-package-", dir=output.parent) as temp:
        paired = Path(temp) / "paired.ipa"
        title_inspection.package(generic, pair, paired, require_memory_report=True)
        return ios.package(paired, library, output, executable_name=FRAMEWORK, bundle_suffix="title-boundary",
                           required_exports=EXPORTS, provenance=manifest, required_app_marker=APP_MARKER)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    builder = sub.add_parser("build")
    builder.add_argument("output", type=Path)
    builder.add_argument("--upstream", type=Path,
                         default=Path(os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM)))
    builder.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    packager = sub.add_parser("package")
    for key in ("generic", "pair", "boundary", "output"):
        packager.add_argument(key, type=Path)
    oracle = sub.add_parser("_windows_fixture")
    oracle.add_argument("library", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output.resolve(), args.upstream.resolve(), args.llvm_bin)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.pair, args.boundary, args.output.resolve()), indent=2))
        else:
            windows_oracle(args.library.resolve())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Title execution boundary: {error}\n")


if __name__ == "__main__":
    main()
