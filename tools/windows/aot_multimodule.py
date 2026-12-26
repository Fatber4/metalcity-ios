#!/usr/bin/env python3
"""Recompile two synthetic PE images and package their shared iOS framework."""

import argparse
import ctypes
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
import aot_runtime as runtime
import ios_toolchain as ios
from analyze_title import inspect_module
from title_import_resolver import ImportResolver

FIXTURE = "metalcity-pe-x64-multimodule-v3"
ABI = 3
FRAMEWORK = "MetalCityAOTMultiModule"
LIBRARY = "metalcity_aot_multimodule.dylib"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_aot_multimodule_version", b"_metalcity_aot_multimodule_run")
MANIFEST = "aot-multimodule-build-manifest.json"
HEADER = aot.ROOT / "SSDProbe/Sources/AOTMultiModuleABI.h"


def named_export(image, spans, directories):
    rva, length = directories[0]
    runtime.within(spans, b".rdata", rva, length)
    if length < 40:
        raise ValueError("Truncated export directory")
    _, _, _, _, module, _, functions, names, targets, strings, ordinals = struct.unpack_from("<IIHHIIIIIII", image, rva)
    if (functions, names) != (1, 1):
        raise ValueError("Expected one named guest export")
    for array, count in ((targets, 4), (strings, 4), (ordinals, 2)):
        runtime.within(spans, b".rdata", array, count)
    if struct.unpack_from("<H", image, ordinals)[0] != 0:
        raise ValueError("Invalid export ordinal")
    target, = struct.unpack_from("<I", image, targets)
    runtime.within(spans, b".text", target, 1)  # Reject forwarded or data exports.
    name_rva, = struct.unpack_from("<I", image, strings)
    return runtime.fixture_name(image, spans, module), runtime.fixture_name(image, spans, name_rva), target


def parse_module(path, *, dll):
    image, spans, dirs, preferred, entry = runtime.map_fixture_image(path, is_dll=dll)
    name, export, target = named_export(image, spans, dirs)
    if name != path.name or (not dll and entry != target):
        raise ValueError("Guest module identity or executable entry mismatch")
    if dll and (dirs[1] != (0, 0) or dirs[12] != (0, 0)):
        raise ValueError("Fixture DLL has an unexpected import")
    import_record = None if dll else runtime.named_import(image, spans, dirs)
    reloc, reloc_size = dirs[5]
    runtime.within(spans, b".reloc", reloc, reloc_size)
    if reloc_size != 12:
        raise ValueError("Expected one DIR64 block")
    return image, {
        "module": name, "export": export, "exportRVA": target, "preferredBase": preferred,
        "imageBytes": len(image), "relocationRVA": reloc, "relocationBytes": reloc_size,
        "data": spans[b".data"], "text": spans[b".text"], "import": import_record,
        "peSHA256": aot.digest(path),
    }


def emit_image(image, meta, label):
    contents = ",\n".join(f"    [{offset}] = {byte}" for offset, byte in enumerate(image) if byte)
    iat = meta["import"][2] if meta["import"] else 0
    data_rva, data_size = meta["data"]
    text_rva, text_size = meta["text"]
    return (
        f'#define {label.upper()}_BYTES {len(image)}\n'
        f'static const u8 {label}_pe[{len(image)}] = {{\n{contents}\n}};\n'
        f'static const Image {label}_image = {{ "{meta["module"]}", "{meta["export"]}", {label}_pe, '
        f'{len(image)}, {data_rva}, {data_size}, {text_rva}, {text_size}, '
        f'{meta["relocationRVA"]}, {meta["relocationBytes"]}, {meta["exportRVA"]}, {iat}, '
        f'{meta["preferredBase"]:#x}ull }};\n'
    )


def generate(clang, linker, scratch):
    game, engine = (scratch / name for name in ("game.exe", "engine.dll"))
    for label in ("game", "engine"):
        ios.run_tool([clang, f"--target={runtime.WINDOWS}", "-c", ios.FIXTURES / f"aot_{label}.s",
                      "-o", scratch / f"{label}.obj"])
    imports = scratch / "engine.lib"
    flags = [linker, "/nodefaultlib", "/timestamp:0"]
    ios.run_tool([*flags, "/dll", "/noentry", "/export:engine_transform", f"/out:{engine}", f"/implib:{imports}",
                  scratch / "engine.obj"])
    ios.run_tool([*flags, "/entry:game_run", "/subsystem:console", "/export:game_run", f"/out:{game}",
                  scratch / "game.obj", imports])
    twin = scratch / "game-native.dll"
    ios.run_tool([*flags, "/dll", "/noentry", "/export:game_run", f"/out:{twin}", scratch / "game.obj", imports])
    return game, engine, twin


def lift(recompiler, pe, label, meta, scratch, log, *, checked=True):
    output = scratch / f"{label}-lifted"
    result = aot.lift_command(recompiler, pe, output)
    evidence = result.stdout + result.stderr
    log.write(f"{pe.name}\n{evidence}\n")
    if result.returncode or "1 functions, 1 lifted, 0 stubbed, 1 units" not in evidence:
        raise ValueError(f"{pe.name} was not fully lifted")
    actual = ios.run_tool([recompiler, "exports", pe]).strip()
    if actual != f'{meta["export"]} {meta["exportRVA"]:#x}':
        raise ValueError(f"{pe.name}: lifter export mismatch: {actual}")
    unit, = output.glob("tu_*.c")
    generated = [unit, *(output / name for name in ("table.c", "rt_unit.c", "rt.h"))]
    guest = unit.read_text(encoding="utf-8")
    operations = re.findall(r"\b[skno]?(?:ld|st)\d+\b(?=\s*\()", guest)
    expected = ["ld64", "sld32", "sld64", "sld64", "sld64", "st64", "st64", "st64"] if label == "game" else ["sld32", "sld64"]
    if sorted(operations) != expected or guest.count("rt_dispatch(c, t)") != (2 if label == "game" else 0):
        raise ValueError(f"{pe.name}: generated memory operations or call count changed")
    prefix = "".join(f"#define {name} {label}_{name}\n" for name in (
        "IMG", "rt_table", "rt_table_n", "rt_unit", "rt_image_id", f'f_{meta["exportRVA"]:x}'))
    sources = []
    for source in generated[:-1]:
        contents = source.read_text(encoding="utf-8")
        if source == unit and checked:
            if contents.count('#include "rt.h"') != 1:
                raise ValueError("Missing compiled memory-check header substitution")
            contents = contents.replace('#include "rt.h"', '#include "aot_multimodule_checked.h"')
        compiled = scratch / f"{label}_{source.name}"
        compiled.write_text(prefix + contents, encoding="utf-8")
        sources.append(compiled)
    meta["generatedSHA256"] = {path.name: aot.digest(path) for path in [*generated, *sources]}
    return output, sources


class Report(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("game", "engine", "target")] + [
        ("game_delta", ctypes.c_int64), ("engine_delta", ctypes.c_int64),
    ] + [(name, ctypes.c_uint32) for name in (
        "game_reloc", "engine_reloc", "registered", "calls", "returns", "output", "game_bytes", "engine_bytes",
        "runtime_bytes", "engine_reads", "first", "second",
    )]


def compare_windows(twin, engine, translated):
    native = ctypes.WinDLL(str(twin.resolve())).game_run
    transform = ctypes.WinDLL(str(engine.resolve())).engine_transform
    for function in (native, transform):
        function.argtypes, function.restype = [ctypes.c_uint32], ctypes.c_uint32
    module = ctypes.WinDLL(str(translated.resolve()))
    version = module.metalcity_aot_multimodule_version
    version.argtypes, version.restype = [], ctypes.c_uint32
    run = module.metalcity_aot_multimodule_run
    run.argtypes, run.restype = [ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(Report)], ctypes.c_int32
    if version() != ABI or ctypes.sizeof(Report) != 88:
        raise ValueError("ABI mismatch in rebuilt Windows module")
    mask = 0xFFFFFFFF
    for seed in (0, 1, 7, 42, 0x80000000, mask, 0x12345678, 12345):
        first = (3 * seed + 17) & mask
        second = (3 * first + 17) & mask
        expected = (second + 29 + seed) & mask
        report = Report()
        if (run(seed, 0, ctypes.byref(report)) or native(seed) != expected or
                (transform(seed), transform(first)) != (first, second) or
                (report.first, report.second, report.output) != (first, second, expected) or
                (report.registered, report.calls, report.returns, report.engine_reads) != (2, 2, 2, 2) or
                (report.game_reloc, report.engine_reloc) != (1, 1) or not report.game_delta or not report.engine_delta or
                not 0 < report.runtime_bytes < 1024 or
                report.game + report.game_bytes > report.engine or not report.engine < report.target < report.engine + report.engine_bytes):
            raise ValueError(f"Native/lifted differential failed for seed {seed}")
    for mode, expected in enumerate((4, 5, 6, 7, 7, 8, 3, 9, 7), start=1):
        report = Report()
        if (run(7, mode, ctypes.byref(report)) != expected or report.calls or report.returns or
                report.output or report.engine_reads):
            raise ValueError(f"Dependency rejection failed for mode {mode}")
    if run(7, 10, ctypes.byref(Report())) != 1 or run(7, 0, None) != 1:
        raise ValueError("Invalid argument was accepted")
    print("PASS: 8 native differential cases, 9 dependency rejection cases and invalid arguments")


def validate_import_binding(game, engine, engine_meta, expected_iat, log):
    game_image = inspect_module(game, game.name)
    engine_image = inspect_module(engine, engine.name)
    binding, = game_image["imports"]
    result = ImportResolver([game_image, engine_image]).resolve(binding["module"], binding["function"])
    if (result["status"], result.get("target"), result.get("rva"), binding["iatRVA"]) != (
        "local export candidate", engine.name, engine_meta["exportRVA"], expected_iat
    ):
        raise ValueError(f"Synthetic ABI v3 import preflight disagrees with the verified binding: {result}")
    log.write("Resolver preflight: synthetic ABI v3 IAT and export RVA agree\n")


def build(output, upstream, llvm_bin, sdk_root, *, keep):
    if os.name != "nt":
        raise ValueError("Windows x64 is required for the native comparison")
    output.mkdir(parents=True, exist_ok=True)
    for name in (MANIFEST, LIBRARY, "aot-multimodule-macho.txt", "aot-multimodule-build.log"):
        (output / name).unlink(missing_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="multimodule-", dir=output))
    try:
        with (output / "aot-multimodule-build.log").open("w", encoding="utf-8") as log:
            try:
                clang, linker, objdump, tools = ios.get_toolchain(llvm_bin)
                coff = ios.find_tool("lld-link", llvm_bin)
                tools["lldLink"] = ios.run_tool([coff, "--version"]).splitlines()[0]
                _, _, sdk_source = ios.sdk_inputs(sdk_root)
                recompiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
                game, engine, twin = generate(clang, coff, scratch)
                game_bytes, game_meta = parse_module(game, dll=False)
                engine_bytes, engine_meta = parse_module(engine, dll=True)
                import_module, import_name, iat = game_meta["import"]
                if (game_meta["export"], import_module.lower(), import_name, engine_meta["export"]) != (
                        "game_run", "engine.dll", "engine_transform", "engine_transform"):
                    raise ValueError("Unexpected actual PE import/export pair")
                validate_import_binding(game, engine, engine_meta, iat, log)
                for path in (game, engine):
                    disassembly = ios.run_tool([objdump, "--private-headers", "-d", path])
                    (output / f"{path.name}-inspection.txt").write_text(disassembly + "\n", encoding="utf-8")
                    shutil.copyfile(path, output / path.name)
                    if path == game:
                        target = game_meta["preferredBase"] + iat
                        calls = re.findall(rf"(?m)^\s*([a-f0-9]+):\s+ff 15 (?:[a-f0-9]{{2}} ){{3}}[a-f0-9]{{2}}\s+"
                                           rf"callq\s+\*[^\n]*\(%rip\)\s+# 0x{target:x}\b", disassembly)
                        if len(calls) != 2:
                            raise ValueError("Disassembly lacks both real IAT calls")
                        game_meta["returnRVAs"] = [int(address, 16) + 6 - game_meta["preferredBase"] for address in calls]
                return_rvas = ", ".join(str(rva) for rva in game_meta["returnRVAs"])
                image_header = scratch / "aot_multimodule_images.h"
                image_header.write_text(emit_image(game_bytes, game_meta, "game") + emit_image(engine_bytes, engine_meta, "engine") +
                                        f'static const char game_import_module[] = "{import_module}";\n'
                                        f'static const char game_import_name[] = "{import_name}";\n'
                                        f'static const u32 game_return_rvas[] = {{ {return_rvas} }};\n', encoding="utf-8")
                lifted, game_sources = lift(recompiler, game, "game", game_meta, scratch, log)
                engine_lifted, engine_sources = lift(recompiler, engine, "engine", engine_meta, scratch, log)
                if (lifted / "rt.h").read_bytes() != (engine_lifted / "rt.h").read_bytes():
                    raise ValueError("Emitted runtime headers disagree")
                bridge = ios.FIXTURES / "aot_multimodule_bridge.c"
                sources = [*game_sources, *engine_sources, bridge]
                headers = upstream / "tools/ios/sysroot/usr/include"
                host = runtime.compile_module(clang, coff, runtime.WINDOWS, scratch, lifted, sources, None, headers)
                passed = ios.run_tool([sys.executable, Path(__file__).resolve(), "compare-host", twin, engine, host])
                print(passed)
                log.write(passed + "\n")
                device = runtime.compile_module(clang, linker, ios.TARGET, scratch, lifted, sources, sdk_root, headers,
                                                library=LIBRARY, install_name=INSTALL_NAME, exports=EXPORTS, bridge_header=HEADER)
                report = ios.inspect_macho(ios.read_library(device), expected_install_name=INSTALL_NAME, required_exports=EXPORTS)
                inspection = ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", device])
                if any(symbol.decode() not in inspection for symbol in EXPORTS):
                    raise ValueError("LLVM inspection failed to find both diagnostic exports")
                (output / "aot-multimodule-macho.txt").write_text(inspection + "\n", encoding="utf-8")
                inputs = [Path(__file__), Path(runtime.__file__), HEADER, image_header, bridge, *(ios.FIXTURES / name for name in (
                    "aot_game.s", "aot_engine.s", "aot_multimodule_checked.h", "aot_host_memory.h", "libSystem-aot-interface.tbd"))]
                manifest = {
                    "fixture": FIXTURE, "abiVersion": ABI, "upstreamRevision": aot.REVISION, "host": sys.platform,
                    "targetTriple": ios.TARGET, "tools": tools, "sdkSource": sdk_source, "reportBytes": ctypes.sizeof(Report),
                    "modules": [game_meta, engine_meta], "sourceSHA256": {file.name: aot.digest(file) for file in inputs},
                    "librarySHA256": aot.digest(device), "libraryBytes": device.stat().st_size, "hostDifferential": passed, **report,
                }
                device.replace(output / LIBRARY)
                (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            except Exception as error:
                log.write(f"Build failed: {error}\n")
                raise
    finally:
        if keep:
            print(f"Retained intermediates in {scratch}")
        else:
            shutil.rmtree(scratch)


def package(generic, library, manifest, output):
    with manifest.open("rb") as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError("Multi-module manifest exceeds size limit")
    data = json.loads(raw)
    if (not isinstance(data, dict) or data.get("fixture") != FIXTURE or data.get("abiVersion") != ABI or
            data.get("host") != "win32" or data.get("upstreamRevision") != aot.REVISION):
        raise ValueError("Expected pinned Windows multi-module ABI v3 provenance")
    modules = data.get("modules")
    if (not isinstance(modules, list) or len(modules) != 2 or
            any(not isinstance(item, dict) or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("peSHA256"))) for item in modules) or
            [item.get("module") for item in modules] != ["game.exe", "engine.dll"]):
        raise ValueError("Missing two-module PE provenance")
    return ios.package(generic, library, output, executable_name=FRAMEWORK, bundle_suffix="aot-multimodule",
                       required_exports=EXPORTS, provenance=data)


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
    for argument in ("generic", "library", "manifest", "output"):
        pack.add_argument(argument, type=Path)
    compare = commands.add_parser("compare-host", help=argparse.SUPPRESS)
    for argument in ("twin", "engine", "translated"):
        compare.add_argument(argument, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin, args.sdk_root, keep=args.keep_intermediates)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.library, args.manifest, args.output), indent=2))
        else:
            compare_windows(args.twin, args.engine, args.translated)
    except (ValueError, OSError, struct.error, zipfile.BadZipFile, plistlib.InvalidFileException, RuntimeError) as error:
        parser.exit(1, f"MetalCity multi-module AOT: {error}\n")


if __name__ == "__main__":
    main()
