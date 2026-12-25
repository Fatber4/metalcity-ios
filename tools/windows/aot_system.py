"""Build the synthetic system API probe using the pinned AOT compiler."""
import argparse
import ctypes
import hashlib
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

FRAMEWORK = "MetalCitySystemProbe"
LIBRARY = "metalcity_system_probe.dylib"
MANIFEST = "system-api-build-manifest.json"
EXPORTS = (b"_metalcity_system_probe_version", b"_metalcity_system_probe_run")
HEADER = aot.ROOT / "SSDProbe/Sources/SystemAPIProbeABI.h"


class Report(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        "calls", "allocated", "released", "opened", "closed", "read", "copied", "checksum",
        "negatives", "live_allocations", "live_handles", "image_bytes",
    )]


def compare(path, native):
    with os.add_dll_directory(str(native.parent.resolve())):
        original = ctypes.WinDLL(str(native.resolve())).system_guest
        original.argtypes, original.restype = [], ctypes.c_uint32
        if original() != sum((11, 23, 37, 41, 53, 67, 79, 83)):
            raise ValueError("Native x86-64 guest checksum mismatch")
    lib = ctypes.WinDLL(str(path.resolve()))
    version = lib.metalcity_system_probe_version
    version.restype = ctypes.c_uint32
    run = lib.metalcity_system_probe_run
    run.argtypes, run.restype = [ctypes.POINTER(Report)], ctypes.c_int32
    report = Report()
    if version() != 1 or run(ctypes.byref(report)) or (
        report.calls, report.allocated, report.released, report.opened, report.closed,
        report.read, report.copied, report.checksum, report.live_allocations, report.live_handles, report.negatives
    ) != (10, 2, 2, 1, 1, 8, 8, sum((11, 23, 37, 41, 53, 67, 79, 83)), 0, 0, 11):
        raise ValueError(f"System guest failed: checksum {report.checksum}, calls {report.calls}")
    print("PASS: translated system guest, 10 imports, checksum 394, resources released")


def build(output, upstream, llvm, sdk, keep):
    if os.name != "nt":
        raise ValueError("Windows x64 is required")
    output.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="system-api-", dir=output))
    for name in (LIBRARY, MANIFEST):
        (output / name).unlink(missing_ok=True)
    try:
        clang, linker, objdump, tools = ios.get_toolchain(llvm)
        coff = ios.find_tool("lld-link", llvm)
        recomp = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
        provider_obj = scratch / "provider.obj"
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-ffreestanding", "-c",
                      ios.FIXTURES / "system_import_provider.c", "-o", provider_obj])
        service_obj = scratch / "services.obj"
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-ffreestanding", "-c",
                      ios.FIXTURES / "system_test_services.c", "-o", service_obj])
        dispatch_obj = scratch / "dispatch.obj"
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-ffreestanding", "-c",
                      ios.FIXTURES / "system_test_dispatch.c", "-o", dispatch_obj])
        tests_obj = scratch / "service-tests.obj"
        tests_dll = scratch / "service-tests.dll"
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-ffreestanding", "-O2", "-c",
                      ios.FIXTURES / "system_test_services_test.c", "-o", tests_obj])
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", f"/out:{tests_dll}",
                      tests_obj, service_obj, dispatch_obj])
        ios.run_tool([sys.executable, Path(__file__).resolve(), "test-services", tests_dll])
        imports = scratch / "system.lib"
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", f"/out:{scratch / 'metalcity_system.dll'}",
                      f"/implib:{imports}", provider_obj, service_obj, dispatch_obj])
        obj, pe = scratch / "guest.obj", scratch / "guest.dll"
        ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c", ios.FIXTURES / "system_guest.s", "-o", obj])
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", "/export:system_guest",
                      f"/out:{pe}", obj, imports])
        native = scratch / "system-native.dll"
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", "/export:system_guest",
                      f"/out:{native}", obj, imports])
        image, spans, directories, preferred, _ = runtime.map_fixture_image(pe)
        module, symbol, iat = runtime.named_import(image, spans, directories)
        if (module, symbol) != ("metalcity_system.dll", "metalcity_system_call"):
            raise ValueError("Unexpected system import")
        disassembly = ios.run_tool([objdump, "--private-headers", "-d", pe])
        (output / "system-guest-inspection.txt").write_text(disassembly, encoding="utf-8")
        target = preferred + iat
        if len(re.findall(rf"callq\s+\*[^\n]*\(%rip\)\s+# 0x{target:x}\b", disassembly)) != 10:
            raise ValueError("Expected ten calls through the named IAT")
        lifted = scratch / "lifted"
        result = aot.lift_command(recomp, pe, lifted)
        log = result.stdout + result.stderr
        (output / "system-api-build.log").write_text(log, encoding="utf-8")
        if result.returncode or "1 functions, 1 lifted, 0 stubbed" not in log:
            raise ValueError(log)
        exports = ios.run_tool([recomp, "exports", pe]).strip()
        match = re.fullmatch(r"system_guest (0x[0-9a-f]+)", exports)
        if not match:
            raise ValueError("Unexpected guest export")
        constants = {"IMAGE_BYTES": len(image), "IAT_RVA": iat, "ENTRY_RVA": int(match[1], 16),
                     "TEXT_RVA": spans[b".text"][0], "TEXT_BYTES": spans[b".text"][1]}
        definitions = "".join(f"#define SYS_{key} {value}u\n" for key, value in constants.items())
        data = ",".join(f"[{i}]={v}" for i, v in enumerate(image) if v)
        (scratch / "system_image.h").write_text(definitions + f"static const u8 sys_pe_image[SYS_IMAGE_BYTES] = {{{data}}};\n",
                                               encoding="utf-8")
        unit, = lifted.glob("tu_*.c")
        code = unit.read_text(encoding="utf-8")
        if code.count("rt_dispatch(c, t)") != 10 or code.count('#include "rt.h"') != 1:
            raise ValueError("Unexpected generated system call structure")
        checked = scratch / "checked.c"
        checked.write_text(code.replace('#include "rt.h"', '#include "system_guest_checked.h"'), encoding="utf-8")
        sources = [checked, lifted / "table.c", lifted / "rt_unit.c", ios.FIXTURES / "system_guest_bridge.c",
                   ios.FIXTURES / "system_test_services.c", ios.FIXTURES / "system_test_dispatch.c"]
        headers = upstream / "tools/ios/sysroot/usr/include"
        host = runtime.compile_module(clang, coff, runtime.WINDOWS, scratch, lifted, sources, None, headers,
                                      bridge_header=HEADER)
        passed = ios.run_tool([sys.executable, Path(__file__).resolve(), "compare", host, native])
        log_path = output / "system-api-build.log"
        with log_path.open("a", encoding="utf-8") as file:
            file.write(passed + "\n")
        device = runtime.compile_module(clang, linker, ios.TARGET, scratch, lifted, sources, sdk, headers,
                                        library=LIBRARY, install_name=f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}",
                                        exports=EXPORTS, bridge_header=HEADER)
        metadata = ios.inspect_macho(ios.read_library(device), expected_install_name=f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}",
                                     required_exports=EXPORTS)
        inspection = ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", device])
        (output / "system-api-macho.txt").write_text(inspection, encoding="utf-8")
        inputs = [Path(__file__), HEADER, *sources[3:], *(ios.FIXTURES / name for name in (
            "system_guest.s", "system_guest_checked.h", "system_import_provider.c", "system_test_services.h",
            "system_test_services_test.c", "aot_host_memory.h", "libSystem-aot-interface.tbd"))]
        manifest = {"fixture": "metalcity-system-test-v1", "abiVersion": 1, "host": "win32",
                    "upstreamRevision": aot.REVISION, "guestSHA256": aot.digest(pe), "imports": [f"{module}!{symbol}"],
                    "sourceSHA256": {p.name: aot.digest(p) for p in inputs}, "generatedSHA256": aot.digest(unit),
                    "librarySHA256": aot.digest(device), "libraryBytes": device.stat().st_size,
                    "hostDifferential": passed, "importSignature": "u32(u32,u32,u32,u32)", **metadata}
        device.replace(output / LIBRARY)
        (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(passed)
    finally:
        if not keep:
            shutil.rmtree(scratch)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    b.add_argument("--llvm-bin", type=Path)
    b.add_argument("--sdk-root", type=Path)
    b.add_argument("--output-dir", type=Path, required=True)
    b.add_argument("--keep-intermediates", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("library", type=Path)
    c.add_argument("native", type=Path)
    test = sub.add_parser("test-services", help=argparse.SUPPRESS)
    test.add_argument("library", type=Path)
    p = sub.add_parser("package")
    for name in ("generic", "library", "manifest", "output"):
        p.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin, args.sdk_root, args.keep_intermediates)
    elif args.command == "compare":
        compare(args.library, args.native)
    elif args.command == "test-services":
        library = ctypes.WinDLL(str(args.library.resolve()))
        line = library.metalcity_system_service_tests()
        if line:
            raise ValueError(f"Synthetic service test failed at line {line}")
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if (manifest.get("fixture"), manifest.get("abiVersion"), manifest.get("host"), manifest.get("upstreamRevision")) != (
            "metalcity-system-test-v1", 1, "win32", aot.REVISION
        ):
            raise ValueError("Unexpected system probe manifest")
        print(json.dumps(ios.package(args.generic, args.library, args.output, executable_name=FRAMEWORK,
                                    bundle_suffix="system-probe", required_exports=EXPORTS, provenance=manifest), indent=2))


if __name__ == "__main__":
    main()
