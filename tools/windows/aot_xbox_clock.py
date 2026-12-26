"""Build the named Kernel32 clock fixture and compare native and lifted execution."""
import argparse
import ctypes
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile

import aot_fixture as aot
import aot_runtime as runtime
import ios_toolchain as ios

FRAMEWORK = "MetalCityXboxClock"
INSTALL = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
LIBRARY = "metalcity_xbox_clock.dylib"
MANIFEST = "xbox-clock-manifest.json"
FIXTURE = "metalcity-xbox-clock-v1"
EXPORTS = (b"_metalcity_xbox_clock_version", b"_metalcity_xbox_clock_run")
HEADER = aot.ROOT / "SSDProbe/Sources/XboxClockABI.h"
APIS = {
    "QueryPerformanceFrequency": "FREQ",
    "QueryPerformanceCounter": "COUNTER",
    "GetTickCount64": "TICKS",
}


def named_clock_imports(image, spans, directories):
    imports, length = directories[1]
    runtime.within(spans, b".rdata", imports, 40)
    lookup, stamp, forward, dll, iat = struct.unpack_from("<IIIII", image, imports)
    if length != 40 or stamp or forward or any(image[imports + 20:imports + 40]):
        raise ValueError("Unexpected clock DLL descriptors")
    module = runtime.fixture_name(image, spans, dll)
    if module.lower() != "kernel32.dll":
        raise ValueError(f"Unsupported clock DLL {module}")
    table_bytes = (len(APIS) + 1) * 8
    for rva in (lookup, iat):
        runtime.within(spans, b".rdata", rva, table_bytes)
    if (lookup == iat or lookup % 8 or iat % 8 or directories[12] != (iat, table_bytes) or
            image[lookup:lookup + table_bytes] != image[iat:iat + table_bytes]):
        raise ValueError("Malformed clock import tables")
    *items, end = struct.unpack_from("<4Q", image, lookup)
    result = {}
    for index, name_rva in enumerate(items):
        runtime.within(spans, b".rdata", name_rva, 2)
        name = runtime.fixture_name(image, spans, name_rva + 2)
        if name not in APIS or name in result:
            raise ValueError(f"Unsupported or duplicate clock import {name}")
        result[name] = iat + index * 8
    if end:
        raise ValueError("Unterminated clock import table")
    return module, result


class Report(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("frequency", "first", "last", "tick_first", "tick_last")]
    _fields_ += [(name, ctypes.c_uint32) for name in ("calls", "rejected", "unknown", "guest")]


def compare(native, lifted):
    guest = ctypes.WinDLL(str(native)).xbox_clock
    guest.argtypes, guest.restype = [ctypes.c_uint32], ctypes.c_uint32
    if guest(0) != 0:
        raise ValueError("Native Kernel32 clock checks failed")
    clock = ctypes.CFUNCTYPE(ctypes.c_uint64)
    run = ctypes.WinDLL(str(lifted)).metalcity_xbox_clock_run
    run.argtypes, run.restype = [clock, ctypes.POINTER(Report)], ctypes.c_int32
    for _ in range(2):
        stamp = itertools.count(100_000_000, 1_000_000)
        now = clock(lambda: next(stamp))
        result = Report()
        if run(now, ctypes.byref(result)) != 0 or (
            result.guest or result.calls != 7 or result.frequency != 1_000_000_000 or
            (result.first, result.last, result.tick_first, result.tick_last) != (1_000_000, 2_000_000, 3, 4) or
            result.rejected != 2 or result.unknown != 1
        ):
            raise ValueError(f"Lifted clock checks failed: {result.guest}, calls {result.calls}")
    print("PASS: native Kernel32 guest and lifted guest, three named imports")
    print("PASS: two lifted pointer rejections, unknown-token rejection and repeat execution")


def build(output, upstream, llvm, sdk):
    if os.name != "nt":
        raise ValueError("Windows x64 is required")
    output.mkdir(parents=True, exist_ok=True)
    for name in (LIBRARY, MANIFEST):
        (output / name).unlink(missing_ok=True)
    log = output / "xbox-clock-build.log"
    log.write_text("", encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory(prefix="xbox-clock-", dir=output) as directory:
            work = Path(directory)
            clang, linker, objdump, _ = ios.get_toolchain(llvm)
            coff = ios.find_tool("lld-link", llvm)
            recompiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
            source = ios.FIXTURES / "xbox_clock.s"
            bridge = ios.FIXTURES / "xbox_clock_bridge.c"
            definition, imports = work / "kernel32.def", work / "kernel32.lib"
            definition.write_text("LIBRARY KERNEL32.dll\nEXPORTS\n" + "\n".join(APIS) + "\n", encoding="ascii")
            ios.run_tool([coff, "/lib", f"/def:{definition}", "/machine:x64", f"/out:{imports}"])
            obj, pe = work / "guest.obj", work / "guest.dll"
            ios.run_tool([clang, f"--target={runtime.WINDOWS}", "-c", source, "-o", obj])
            ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", "/export:xbox_clock",
                          f"/out:{pe}", obj, imports])
            image, spans, directories, preferred, _ = runtime.map_fixture_image(pe)
            module, found = named_clock_imports(image, spans, directories)
            disassembly = ios.run_tool([objdump, "--private-headers", "-d", pe])
            (output / "xbox-clock-pe.txt").write_text(disassembly, encoding="utf-8")
            destinations = re.findall(r"callq\s+\*[^\n]*\(%rip\)\s+# 0x([0-9a-f]+)", disassembly)
            if sorted(int(target, 16) - preferred for target in destinations) != sorted(
                [found["QueryPerformanceCounter"]] * 3 +
                [found["QueryPerformanceFrequency"]] * 2 + [found["GetTickCount64"]] * 2
            ):
                raise ValueError("Unexpected import call sites")
            lifted = work / "lifted"
            result = aot.lift_command(recompiler, pe, lifted)
            log.write_text(result.stdout + result.stderr, encoding="utf-8")
            match = re.fullmatch(r"xbox_clock (0x[0-9a-f]+)", ios.run_tool([recompiler, "exports", pe]).strip())
            if result.returncode or "1 functions, 1 lifted, 0 stubbed" not in result.stdout + result.stderr or not match:
                raise ValueError(f"Could not lift clock fixture. See {log}")
            constants = {"IMAGE_BYTES": len(image), "ENTRY_RVA": int(match[1], 16),
                         "TEXT_RVA": spans[b".text"][0], "TEXT_BYTES": spans[b".text"][1]}
            constants.update({f"{APIS[name]}_IAT": rva for name, rva in found.items()})
            defines = "".join(f"#define CLOCK_{key} {value}u\n" for key, value in constants.items())
            data = ",".join(f"[{i}]={b}" for i, b in enumerate(image) if b)
            (work / "xbox_clock_image.h").write_text(
                defines + f"static const u8 clock_pe_image[CLOCK_IMAGE_BYTES] = {{{data}}};\n", encoding="utf-8")
            unit, = lifted.glob("tu_*.c")
            code = unit.read_text(encoding="utf-8")
            if code.count("rt_dispatch(c, t)") != 7 or code.count('#include "rt.h"') != 1:
                raise ValueError("Unexpected lifted import dispatch")
            checked = work / "checked.c"
            checked.write_text(code.replace('#include "rt.h"', '#include "system_guest_checked.h"'), encoding="utf-8")
            sources = [checked, lifted / "table.c", lifted / "rt_unit.c", bridge]
            headers = upstream / "tools/ios/sysroot/usr/include"
            native_host = runtime.compile_module(clang, coff, runtime.WINDOWS, work, lifted, sources, None,
                                                 headers, bridge_header=HEADER)
            evidence = ios.run_tool([sys.executable, Path(__file__).resolve(), "compare", pe, native_host])
            with log.open("a", encoding="utf-8") as file:
                file.write(evidence + "\n")
            print(evidence)
            device = runtime.compile_module(clang, linker, ios.TARGET, work, lifted, sources, sdk, headers,
                                            library=LIBRARY, install_name=INSTALL, exports=EXPORTS, bridge_header=HEADER)
            metadata = ios.inspect_macho(ios.read_library(device), expected_install_name=INSTALL, required_exports=EXPORTS)
            (output / "xbox-clock-macho.txt").write_text(
                ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", device]), encoding="utf-8")
            inputs = [source, bridge, HEADER, Path(__file__), ios.FIXTURES / "system_guest_checked.h",
                      ios.FIXTURES / "aot_host_memory.h"]
            manifest = {"fixture": FIXTURE, "abiVersion": 1, "host": "win32", "upstreamRevision": aot.REVISION,
                        "imports": [f"{module}!{name}" for name in found], "guestSHA256": aot.digest(pe),
                        "generatedSHA256": aot.digest(unit),
                        "sourceSHA256": {p.name: aot.digest(p) for p in inputs}, "librarySHA256": aot.digest(device),
                        "libraryBytes": device.stat().st_size, "hostDifferential": evidence, **metadata}
            shutil.copyfile(device, output / LIBRARY)
            (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except Exception as error:
        with log.open("a", encoding="utf-8") as file:
            file.write(str(error) + "\n")
        raise


def package(generic, library, manifest, output):
    evidence = json.loads(manifest.read_text(encoding="utf-8"))
    if (evidence.get("fixture"), evidence.get("abiVersion"), evidence.get("upstreamRevision")) != (
        FIXTURE, 1, aot.REVISION
    ):
        raise ValueError("Unexpected Xbox clock manifest")
    return ios.package(generic, library, output, executable_name=FRAMEWORK, bundle_suffix="xbox-clock",
                       required_exports=EXPORTS, provenance=evidence,
                       required_app_marker=f"Frameworks/{FRAMEWORK}.framework/{FRAMEWORK}".encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compiler = sub.add_parser("build")
    compiler.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    compiler.add_argument("--llvm-bin", type=Path)
    compiler.add_argument("--sdk-root", type=Path)
    compiler.add_argument("--output-dir", type=Path, required=True)
    packaging = sub.add_parser("package")
    for name in ("generic", "library", "manifest", "output"):
        packaging.add_argument(name, type=Path)
    differential = sub.add_parser("compare")
    differential.add_argument("native", type=Path)
    differential.add_argument("lifted", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin, args.sdk_root)
    elif args.command == "compare":
        compare(args.native, args.lifted)
    else:
        print(json.dumps(package(args.generic, args.library, args.manifest, args.output), indent=2))


if __name__ == "__main__":
    main()
