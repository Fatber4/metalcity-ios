#!/usr/bin/env python3
"""Build and validate the relocated, indirectly dispatched BareMetalVI fixture."""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import sys
import tempfile
import zipfile

import aot_fixture as aot
import ios_toolchain as ios

FIXTURE = "metalcity-pe-x64-runtime-v2"
ABI_VERSION = 2
LIBRARY = "metalcity_aot_runtime.dylib"
MANIFEST = "aot-runtime-build-manifest.json"
FRAMEWORK = "MetalCityAOTRuntime"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_aot_runtime_version", b"_metalcity_aot_runtime_run")
GUEST_EXPORTS = ("metalcity_runtime_guest", "metalcity_guest_first", "metalcity_guest_second")
PROVIDER = "metalcity_imports.dll"
TRANSFORM = "metalcity_host_transform"
WINDOWS = "x86_64-pc-windows-msvc"
BRIDGE_HEADER = aot.ROOT / "SSDProbe/Sources/AOTRuntimeABI.h"


def map_fixture_image(pe, *, is_dll=True):
    """Map the bounded five-section fixture shared by the ABI v2 and v3 builds."""
    data = pe.read_bytes()
    if not 64 <= len(data) <= 65536 or data[:2] != b"MZ":
        raise ValueError("Expected a bounded synthetic PE")
    (offset,) = struct.unpack_from("<I", data, 60)
    if offset > len(data) - 264 or data[offset:offset + 4] != b"PE\0\0":
        raise ValueError("Invalid PE header")
    machine, count, _, _, _, opt_size, flags = struct.unpack_from("<HHIIIHH", data, offset + 4)
    opt = offset + 24
    (magic,) = struct.unpack_from("<H", data, opt)
    if (machine, magic, opt_size, count) != (0x8664, 0x20B, 240, 5) or bool(flags & 0x2000) != is_dll:
        raise ValueError("Unexpected AMD64 PE32+ fixture type")
    (entry,) = struct.unpack_from("<I", data, opt + 16)
    preferred, alignment = struct.unpack_from("<QI", data, opt + 24)
    size, headers = struct.unpack_from("<II", data, opt + 56)
    (directory_count,) = struct.unpack_from("<I", data, opt + 108)
    sections = opt + opt_size
    if (bool(entry) == is_dll or directory_count != 16 or alignment != 4096 or
            not 65536 <= preferred <= (1 << 64) - 1 - size or preferred % 65536 or
            not sections + count * 40 <= headers <= min(size, len(data), 4096) or
            not size <= 65536 or size % alignment):
        raise ValueError("Unexpected PE image layout")
    directories = [struct.unpack_from("<II", data, opt + 112 + index * 8) for index in range(16)]
    if any(pair != (0, 0) for index, pair in enumerate(directories) if index not in (0, 1, 3, 5, 12)):
        raise ValueError("Unexpected PE directory")

    image = bytearray(size)
    image[:headers] = data[:headers]
    spans = {}
    raw_end = headers
    mapped_end = headers
    for index in range(count):
        name, length, rva, raw_length, raw = struct.unpack_from("<8sIIII", data, sections + index * 40)
        name = name.rstrip(b"\0")
        if (name in spans or not length or length > raw_length or rva % alignment or
                not mapped_end <= rva <= size - max(length, raw_length) or
                not raw_end <= raw <= len(data) - raw_length):
            raise ValueError("Invalid or overlapping fixture section")
        spans[name] = (rva, length)
        image[rva:rva + length] = data[raw:raw + length]
        mapped_end = rva + max(length, raw_length)
        raw_end = raw + raw_length
    if spans.keys() != {b".text", b".rdata", b".data", b".pdata", b".reloc"}:
        raise ValueError("Unexpected PE section names")
    return image, spans, directories, preferred, entry


def within(spans, name, rva, length):
    base, size = spans[name]
    if not base <= rva <= base + size - length or length <= 0:
        raise ValueError(f"{name!r} does not contain RVA {rva:#x} ({length} bytes)")


def fixture_name(image, spans, rva):
    within(spans, b".rdata", rva, 1)
    base, size = spans[b".rdata"]
    end = image.find(0, rva, min(base + size, rva + 64))
    if end < 0:
        raise ValueError("Unterminated fixture name")
    name = image[rva:end].decode("ascii")
    if not re.fullmatch(r"[a-zA-Z0-9_.]+", name):
        raise ValueError("Invalid fixture name")
    return name


def named_import(image, spans, directories):
    imports, import_bytes = directories[1]
    within(spans, b".rdata", imports, 40)
    lookup, time, forward, dll, iat = struct.unpack_from("<IIIII", image, imports)
    if import_bytes != 40 or time or forward or any(image[imports + 20:imports + 40]):
        raise ValueError("Expected one PE import descriptor and its terminator")
    within(spans, b".rdata", lookup, 16)
    within(spans, b".rdata", iat, 16)
    hint_name, terminator = struct.unpack_from("<QQ", image, lookup)
    within(spans, b".rdata", hint_name, 2)
    if (lookup == iat or lookup % 8 or iat % 8 or terminator or directories[12] != (iat, 16)
            or struct.unpack_from("<QQ", image, iat) != (hint_name, 0)):
        raise ValueError("Unexpected PE lookup or address table")
    return fixture_name(image, spans, dll), fixture_name(image, spans, hint_name + 2), iat


def image_layout(pe):
    """Map ABI v2's fixture and resolve its single named IAT slot."""
    image, spans, directories, preferred, _ = map_fixture_image(pe)
    dll, symbol, iat = named_import(image, spans, directories)
    if (dll, symbol) != (PROVIDER, TRANSFORM):
        raise ValueError("Unexpected ABI v2 PE import name")
    reloc_rva, reloc_bytes = directories[5]
    within(spans, b".reloc", reloc_rva, reloc_bytes)
    data_rva, data_bytes = spans[b".data"]
    text_rva, text_bytes = spans[b".text"]
    if reloc_bytes < 16 or data_bytes != 28:
        raise ValueError("Unexpected initialized data or relocation length")
    return image, {
        "PREFERRED": preferred, "IMAGE_BYTES": len(image), "DATA_RVA": data_rva, "DATA_BYTES": data_bytes,
        "RELOC_RVA": reloc_rva, "RELOC_BYTES": reloc_bytes, "IAT_RVA": iat,
        "TEXT_RVA": text_rva, "TEXT_BYTES": text_bytes,
    }


def generate_guest(clang, linker, scratch):
    provider = scratch / PROVIDER
    transform = scratch / "provider.obj"
    imports = scratch / "metalcity_imports.lib"
    guest = scratch / "guest.obj"
    pe = scratch / "guest.dll"
    ios.run_tool([clang, f"--target={WINDOWS}", "-O2", "-ffreestanding", "-c",
                  ios.FIXTURES / "aot_runtime_transform.c", "-o", transform])
    ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0",
                  f"/export:{TRANSFORM}", f"/out:{provider}", f"/implib:{imports}", transform])
    ios.run_tool([clang, f"--target={WINDOWS}", "-c", ios.FIXTURES / "aot_runtime_guest.s", "-o", guest])
    ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0",
                  *(f"/export:{name}" for name in GUEST_EXPORTS), f"/out:{pe}", guest, imports])
    return pe


def compile_module(clang, linker, target, scratch, lifted, sources, sdk_root, headers, *,
                   library=LIBRARY, install_name=INSTALL_NAME, exports=EXPORTS, bridge_header=BRIDGE_HEADER):
    objects = []
    includes = ["-isysroot", sdk_root] if sdk_root else ["-isystem", headers]
    for source in sources:
        obj = scratch / f"{target}-{source.stem}.o"
        ios.run_tool([clang, f"--target={target}", "-O2", "-ffreestanding", "-fvisibility=hidden",
                      "-fno-stack-protector", "-I", lifted, "-I", scratch, "-I", ios.FIXTURES,
                      "-I", bridge_header.parent, *includes, "-c", source, "-o", obj])
        objects.append(obj)
    if target == WINDOWS:
        module = scratch / "recompiled-host.dll"
        ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", f"/out:{module}", *objects])
    else:
        sdk_version, sdk_flags, _ = ios.sdk_inputs(sdk_root)
        if not sdk_root:
            sdk_flags = [ios.FIXTURES / "libSystem-aot-interface.tbd"]
        module = scratch / library
        ios.run_tool([linker, "-dylib", "-arch", "arm64", "-platform_version", "ios", "17.0", sdk_version,
                      "-install_name", install_name, "-undefined", "error", "-no_adhoc_codesign",
                      *(arg for symbol in exports for arg in ("-exported_symbol", symbol.decode())),
                      "-o", module, *objects, *sdk_flags])
    return module


class Report(ctypes.Structure):
    _fields_ = [("delta", ctypes.c_int64)] + [(name, ctypes.c_uint32) for name in (
        "relocations", "image_bytes", "dispatches", "target", "imports", "argument", "returned", "output", "mapped", "metadata_bytes",
    )]


def compare_windows(pe, rebuilt, layout_path):
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    original = ctypes.WinDLL(str(pe.resolve())).metalcity_runtime_guest
    original.argtypes, original.restype = [ctypes.c_uint32] * 2, ctypes.c_uint32
    module = ctypes.WinDLL(str(rebuilt.resolve()))
    version = module.metalcity_aot_runtime_version
    version.argtypes, version.restype = [], ctypes.c_uint32
    run = module.metalcity_aot_runtime_run
    run.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(Report)]
    run.restype = ctypes.c_int32
    if version() != ABI_VERSION or ctypes.sizeof(Report) != 48:
        raise ValueError("Windows runtime ABI mismatch")
    mask = 0xFFFFFFFF
    for seed in (0, 1, 7, 42, 0x80000000, mask):
        data = (41 + seed) & mask
        transformed = (data * 5 + 17) & mask
        for mode, value, target in ((0, data, 0), (1, (data + 19) & mask, layout["FIRST_RVA"]),
                                    (2, (data * 3 + 7) & mask, layout["SECOND_RVA"]),
                                    (5, transformed ^ 170, layout["IAT_RVA"])):
            report = Report()
            status = run(seed, mode, ctypes.byref(report))
            if (status or original(seed, mode) != value or report.output != value or not report.mapped
                    or not report.delta or report.relocations != 3 or report.image_bytes != layout["IMAGE_BYTES"]
                    or not 0 < report.metadata_bytes < 1024
                    or report.dispatches != int(mode != 0) or report.target != target
                    or report.imports != int(mode == 5)
                    or (mode == 5 and (report.argument, report.returned) != (data, transformed))):
                raise ValueError(f"Differential mismatch: seed {seed}, mode {mode}, status {status}, output {report.output}")
    for mode, expected, target in ((3, 4, layout["DATA_RVA"] + 24), (4, 4, 0),
                                   (6, 5, layout["IAT_RVA"]), (7, 6, layout["IAT_RVA"])):
        report = Report()
        if (run(7, mode, ctypes.byref(report)) != expected or report.target != target
                or report.dispatches != 1 or report.imports or report.output or not report.mapped):
            raise ValueError(f"Rejection test failed for mode {mode}")
    for mode, expected in ((8, 65536), (9, -65536)):
        report = Report()
        if run(7, mode, ctypes.byref(report)) or report.delta != expected or report.relocations != 3:
            raise ValueError(f"Relocation delta check failed for mode {mode}")
    for mode in range(10, 15):
        if run(7, mode, ctypes.byref(Report())) != 3:
            raise ValueError(f"Invalid relocation accepted for mode {mode}")
    if run(7, 15, ctypes.byref(Report())) != 1 or run(7, 0, None) != 1:
        raise ValueError("Invalid run argument accepted")
    print("PASS: 24 native x86-64 comparisons, 4 dispatch/import rejections, 7 relocation checks and invalid run arguments")


def build(output, upstream, llvm_bin, sdk_root, *, keep_intermediates):
    if os.name != "nt":
        raise ValueError("This fixture requires the native Windows x64 differential check")
    output.mkdir(parents=True, exist_ok=True)
    clang, linker, objdump, versions = ios.get_toolchain(llvm_bin)
    coff_linker = ios.find_tool("lld-link", llvm_bin)
    versions["lldLink"] = ios.run_tool([coff_linker, "--version"]).splitlines()[0]
    _, _, sdk_source = ios.sdk_inputs(sdk_root)
    for stale in (LIBRARY, MANIFEST, "aot-runtime-build.log", "aot-runtime-macho.txt", "aot-runtime-guest.dll",
                  "aot-runtime-guest-disassembly.txt"):
        (output / stale).unlink(missing_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="aot-runtime-", dir=output))
    try:
        log_path = output / "aot-runtime-build.log"
        with log_path.open("w", encoding="utf-8") as log:
            try:
                recompiler = aot.prepare_recompiler(
                    upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
                pe = generate_guest(clang, coff_linker, scratch)
                shutil.copyfile(pe, output / "aot-runtime-guest.dll")
                image, layout = image_layout(pe)
                disassembly = ios.run_tool([objdump, "--private-headers", "-d", pe])
                (output / "aot-runtime-guest-disassembly.txt").write_text(disassembly + "\n", encoding="utf-8")
                iat_address = layout["PREFERRED"] + layout["IAT_RVA"]
                if (not re.search(r"callq\s+\*%r10\b", disassembly) or
                        not re.search(rf"callq\s+\*[^\n]*\(%rip\)\s+# 0x{iat_address:x}\b", disassembly) or
                        not re.search(r"movl\s+\(%r10\), %eax", disassembly)):
                    raise ValueError("LLVM disassembly does not show both indirect calls and relocated data load")
                exports = ios.run_tool([recompiler, "exports", pe])
                values = {name: int(rva, 16) for name, rva in re.findall(r"^(\w+) (0x[0-9a-f]+)$", exports, re.M)}
                if (values.keys() != set(GUEST_EXPORTS) or len(set(values.values())) != 3 or
                        any(not layout["TEXT_RVA"] <= rva < layout["TEXT_RVA"] + layout["TEXT_BYTES"]
                            for rva in values.values())):
                    raise ValueError(f"Unexpected guest exports: {exports}")
                layout.update(zip(("ENTRY_RVA", "FIRST_RVA", "SECOND_RVA"), (values[name] for name in GUEST_EXPORTS)))
                (scratch / "layout.json").write_text(json.dumps(layout), encoding="utf-8")
                definitions = "".join(f"#define MC_{name} {value:#x}ull\n" for name, value in layout.items())
                initializer = "".join(f"    [{index}] = {byte},\n" for index, byte in enumerate(image) if byte)
                (scratch / "aot_runtime_image.h").write_text(
                    definitions + "static const u8 mc_pe_image[MC_IMAGE_BYTES] = {\n" + initializer + "};\n",
                    encoding="utf-8")
                lifted = scratch / "lifted"
                result = aot.lift_command(recompiler, pe, lifted)
                lift_log = result.stdout + result.stderr
                log.write(exports + "\n" + lift_log)
                if result.returncode or not re.search(r"\b3 functions, 3 lifted, 0 stubbed, 1 units\b", lift_log):
                    raise ValueError("Pinned lifter did not lift all three guest functions")
                unit, = lifted.glob("tu_*.c")
                source = unit.read_text(encoding="utf-8")
                memory_ops = re.findall(r"\b[skno]?(?:ld|st)\d+\b(?=\s*\()", source)
                if (source.count('#include "rt.h"') != 1 or source.count("rt_dispatch(c, t)") != 2 or
                        sorted(memory_ops) != ["sld32", "sld64", "sld64", "sld64", "sld64", "st64", "st64"]):
                    raise ValueError("Generated dispatch or guarded memory operations changed")
                checked = scratch / "checked_guest.c"
                checked.write_text(source.replace('#include "rt.h"', '#include "aot_runtime_checked.h"'), encoding="utf-8")
                emitted = [unit, *(lifted / name for name in ("rt.h", "table.c", "rt_unit.c"))]
                sources = [checked, *emitted[2:], ios.FIXTURES / "aot_runtime_bridge.c",
                           ios.FIXTURES / "aot_runtime_transform.c"]
                headers = upstream / "tools/ios/sysroot/usr/include"
                host = compile_module(clang, coff_linker, WINDOWS, scratch, lifted, sources, None, headers)
                host_log = ios.run_tool([sys.executable, Path(__file__).resolve(), "compare-host",
                                         pe, host, scratch / "layout.json"])
                log.write(host_log + "\n")
                print(host_log)
                module = compile_module(clang, linker, ios.TARGET, scratch, lifted, sources, sdk_root, headers)
                raw = ios.read_library(module)
                metadata = ios.inspect_macho(raw, expected_install_name=INSTALL_NAME, required_exports=EXPORTS)
                inspection = ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", module])
                if not all(symbol.decode() in inspection for symbol in EXPORTS):
                    raise ValueError("LLVM inspection did not find both runtime exports")
                (output / "aot-runtime-macho.txt").write_text(inspection + "\n", encoding="utf-8")
                source_paths = [Path(__file__), BRIDGE_HEADER, *(ios.FIXTURES / name for name in (
                    "aot_runtime_guest.s", "aot_runtime_transform.c", "aot_runtime_bridge.c",
                    "aot_runtime_checked.h", "aot_host_memory.h", "libSystem-aot-interface.tbd"))]
                manifest = {
                    "fixture": FIXTURE, "abiVersion": ABI_VERSION, "upstreamRevision": aot.REVISION, "host": sys.platform,
                    "targetTriple": ios.TARGET, "tools": versions, "sdkSource": sdk_source, "guestSHA256": aot.digest(pe),
                    "sourceSHA256": {path.name: aot.digest(path) for path in source_paths},
                    "generatedSHA256": {path.name: aot.digest(path) for path in [*emitted, checked, scratch / "aot_runtime_image.h"]},
                    "librarySHA256": hashlib.sha256(raw).hexdigest(), "libraryBytes": len(raw), "guestImageBytes": len(image),
                    "guestStackBytes": 512, "cpuStateBytes": 656, "reportBytes": 48, "layout": layout,
                    "hostDifferential": host_log, **metadata,
                }
                module.replace(output / LIBRARY)
                (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            except Exception as error:
                log.write(f"\nBuild failed: {error}\n")
                raise
    finally:
        if keep_intermediates:
            print(f"Retained runtime intermediates in {scratch}")
        else:
            shutil.rmtree(scratch)


def package(generic, library, manifest, output):
    with manifest.open("rb") as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError("Runtime manifest exceeds the size limit")
    values = json.loads(raw)
    if (not isinstance(values, dict) or values.get("fixture") != FIXTURE or values.get("abiVersion") != ABI_VERSION
            or values.get("upstreamRevision") != aot.REVISION or values.get("host") != "win32"
            or not re.fullmatch(r"[a-f0-9]{64}", str(values.get("guestSHA256")))):
        raise ValueError("Expected the pinned Windows runtime fixture and ABI v2")
    return ios.package(generic, library, output, executable_name=FRAMEWORK, bundle_suffix="aot-runtime",
                       required_exports=EXPORTS, provenance=values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    config = commands.add_parser("build")
    config.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    config.add_argument("--llvm-bin", type=Path)
    config.add_argument("--sdk-root", type=Path)
    config.add_argument("--output-dir", type=Path, required=True)
    config.add_argument("--keep-intermediates", action="store_true")
    pack = commands.add_parser("package")
    for name in ("generic", "library", "manifest", "output"):
        pack.add_argument(name, type=Path)
    compare = commands.add_parser("compare-host", help=argparse.SUPPRESS)
    for name in ("guest", "lifted", "layout"):
        compare.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin, args.sdk_root,
                  keep_intermediates=args.keep_intermediates)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.library, args.manifest, args.output), indent=2))
        else:
            compare_windows(args.guest, args.lifted, args.layout)
    except (ValueError, OSError, struct.error, zipfile.BadZipFile, plistlib.InvalidFileException, RuntimeError) as error:
        parser.exit(1, f"MetalCity AOT runtime: {error}\n")


if __name__ == "__main__":
    main()
