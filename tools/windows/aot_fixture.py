#!/usr/bin/env python3
"""Recompile the checked-in PE fixture with the pinned BareMetalVI-iOS lifter."""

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
import subprocess
import sys
import tempfile
import zipfile

import ios_toolchain as ios


ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / ".external/research/BareMetalVI-iOS"
REPOSITORY = "https://github.com/Zapre/BareMetalVI-iOS.git"
REVISION = "e704259a1e9da89fb20d0daf8e182c8268bab8b3"
RUST = "1.98.1"
FIXTURE = "metalcity-pe-x64-loop-v1"
ABI_VERSION = 1
LIBRARY = "metalcity_aot.dylib"
INSTALL_NAME = "@rpath/MetalCityAOT.framework/MetalCityAOT"
EXPORTS = (b"_metalcity_aot_abi_version", b"_metalcity_aot_run")
MANIFEST = "aot-build-manifest.json"
INSPECTION = "aot-macho-inspection.txt"
CASES = ((0, 0), (1, 1), (7, 2), (42, 3), (0xFFFFFFFF, 4), (0x80000000, 32))
MASK = 0xFFFFFFFF


def expected(seed, count):
    accumulator = seed
    for step in range(count, 0, -1):
        accumulator = (accumulator + step) & MASK
        if step % 2:
            accumulator ^= 0x55
    return (3 * accumulator + 7) & MASK


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_upstream(upstream):
    git = shutil.which("git")
    if not git:
        raise ValueError("Install Git to verify the pinned BareMetalVI-iOS source.")
    if not upstream.exists():
        upstream.parent.mkdir(parents=True, exist_ok=True)
        ios.run_tool([git, "clone", "--no-checkout", REPOSITORY, upstream])
        ios.run_tool([git, "-C", upstream, "checkout", "--detach", REVISION])
    revision = ios.run_tool([git, "-C", upstream, "rev-parse", "HEAD"])
    dirty = ios.run_tool([git, "-C", upstream, "status", "--porcelain", "--untracked-files=no"])
    if revision != REVISION or dirty:
        raise ValueError(f"Use a clean checkout of BareMetalVI-iOS {REVISION} via -Upstream. Found {revision}.")


def prepare_recompiler(upstream, target):
    cargo = shutil.which("cargo")
    if not cargo:
        raise ValueError("Install Rustup with Rust 1.98.1. On Windows use the MSVC Rust toolchain.")
    verify_upstream(upstream)
    try:
        ios.run_tool([cargo, f"+{RUST}", "build", "--release", "--locked", "--manifest-path",
                      upstream / "Cargo.toml", "--target-dir", target, "-p", "baremetal-recomp"])
    except ValueError as error:
        raise ValueError(f"{error}\nOn Windows open the x64 Visual Studio Developer PowerShell with C++ Build Tools and a Windows SDK.") from error
    filename = "baremetal-recomp" + (".exe" if os.name == "nt" else "")
    return target / "release" / filename


def generate_pe(clang, coff_linker, output, *, unsupported=False):
    obj = output.with_suffix(".obj")
    defines = ["-DMETALCITY_UNSUPPORTED_PROBE"] if unsupported else []
    ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-x", "assembler-with-cpp", *defines,
                  "-c", ios.FIXTURES / "aot_guest.s", "-o", obj])
    ios.run_tool([coff_linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0",
                  "/export:metalcity_guest", f"/out:{output}", obj])


def validate_pe(path):
    data = path.read_bytes()
    if len(data) < 64 or len(data) > 1024 * 1024 or data[:2] != b"MZ":
        raise ValueError("Expected a small PE32+ fixture")
    pe, = struct.unpack_from("<I", data, 0x3C)
    if pe > len(data) - 264 or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Invalid PE header")
    machine, _, _, _, _, optional_size, flags = struct.unpack_from("<HHIIIHH", data, pe + 4)
    opt = pe + 24
    magic, = struct.unpack_from("<H", data, opt)
    if machine != 0x8664 or magic != 0x20B or optional_size != 240 or not flags & 0x2000:
        raise ValueError("Expected an AMD64 PE32+ DLL")
    entry, = struct.unpack_from("<I", data, opt + 16)
    size, = struct.unpack_from("<I", data, opt + 56)
    directories, = struct.unpack_from("<I", data, opt + 108)
    if entry or not 0 < size <= 64 * 1024 or directories != 16:
        raise ValueError("Fixture has an entry point or an unexpected guest image size")
    # This fixture needs no imports, PE base relocations or TLS callbacks.
    for index in (1, 5, 9, 13):
        if struct.unpack_from("<II", data, opt + 112 + index * 8) != (0, 0):
            raise ValueError("Fixture has external imports, relocations or TLS")
    return size


def lift_command(recompiler, pe, directory):
    env = {key: value for key, value in os.environ.items() if not key.startswith("BAREMETAL_LIFT_")}
    return subprocess.run([recompiler, "lift-split", pe, directory, "64"], env=env, text=True,
                          encoding="utf-8", errors="replace", capture_output=True)


def negative_checks(recompiler, clang, coff_linker, scratch):
    invalid = scratch / "invalid.dll"
    invalid.write_bytes(b"not a PE file")
    bad_pe = lift_command(recompiler, invalid, scratch / "invalid-lift")
    if not bad_pe.returncode:
        raise ValueError("The recompiler accepted the invalid PE fixture")
    unsupported = scratch / "unsupported.dll"
    generate_pe(clang, coff_linker, unsupported, unsupported=True)
    bad_opcode = lift_command(recompiler, unsupported, scratch / "unsupported-lift")
    if not bad_opcode.returncode or "rdmsr" not in bad_opcode.stderr.lower():
        raise ValueError(f"RDMSR was not explicitly rejected:\n{bad_opcode.stderr}")
    return f"Invalid PE: {bad_pe.stderr}\nUnsupported RDMSR: {bad_opcode.stderr}"


def compile_module(clang, linker, target, scratch, lifted, sources, headers, image_bytes, entry_rva, sdk_root):
    objects = []
    includes = ["-isysroot", sdk_root] if sdk_root else ["-isystem", headers]
    for source in sources:
        obj = scratch / f"{target}-{source.stem}.o"
        ios.run_tool([
            clang, f"--target={target}", "-O2", "-ffreestanding", "-fvisibility=hidden",
            "-fno-stack-protector", "-I", lifted, *includes,
            f"-DMETALCITY_IMAGE_BYTES={image_bytes}", f"-DMETALCITY_ENTRY_RVA={entry_rva}",
            "-c", source, "-o", obj,
        ])
        objects.append(obj)
    if target.startswith("x86_64"):
        module = scratch / "recompiled-host.dll"
        ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", f"/out:{module}", *objects])
    else:
        version, sdk_flags, _ = ios.sdk_inputs(sdk_root)
        if not sdk_root:
            sdk_flags = [ios.FIXTURES / "libSystem-aot-interface.tbd"]
        module = scratch / LIBRARY
        symbols = [arg for symbol in EXPORTS for arg in ("-exported_symbol", symbol.decode())]
        ios.run_tool([linker, "-dylib", "-arch", "arm64", "-platform_version", "ios", "17.0", version,
                      "-install_name", INSTALL_NAME, *symbols, "-undefined", "error", "-no_adhoc_codesign",
                      "-o", module, *objects, *sdk_flags])
    return module


def differential_check(guest, lifted):
    """Run our own two locally built DLLs in a disposable Windows process."""
    original = ctypes.WinDLL(str(guest.resolve())).metalcity_guest
    original.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    original.restype = ctypes.c_uint32
    module = ctypes.WinDLL(str(lifted.resolve()))
    abi = module.metalcity_aot_abi_version
    abi.argtypes, abi.restype = [], ctypes.c_uint32
    call = module.metalcity_aot_run
    call.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    call.restype = ctypes.c_int32
    if abi() != ABI_VERSION:
        raise ValueError("Host recompiled DLL presented the wrong ABI version")
    count = 0
    for seed, iterations in [*CASES, *((n * 0x1020304 & MASK, n % 33) for n in range(128))]:
        value = ctypes.c_uint32()
        status = call(seed, iterations, ctypes.byref(value))
        observed = original(seed, iterations)
        if status or value.value != observed or observed != expected(seed, iterations):
            raise ValueError(f"Differential mismatch for {(seed, iterations)}: original={observed}, translated={value.value}, status={status}")
        count += 1
    if call(0, 33, ctypes.byref(value)) != 1 or call(0, 0, None) != 1:
        raise ValueError("Host bridge accepted an invalid count or output pointer")
    print(f"PASS: {count} cases matched original x86-64 PE execution and independent reference")


def build(output, upstream, llvm_bin, sdk_root, *, keep_intermediates=False):
    output.mkdir(parents=True, exist_ok=True)
    clang, linker, objdump, versions = ios.get_toolchain(llvm_bin)
    coff_linker = ios.find_tool("lld-link", llvm_bin)
    versions["lldLink"] = ios.run_tool([coff_linker, "--version"]).splitlines()[0]
    sdk_version, _, sdk_source = ios.sdk_inputs(sdk_root)
    recompiler = prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
    inputs = [Path(__file__), Path(ios.__file__), recompiler, clang, linker, coff_linker,
              *(ios.FIXTURES / name for name in ("aot_guest.s", "aot_bridge.c", "aot_host_memory.h",
                                                "libSystem-aot-interface.tbd"))]
    if sdk_root:
        inputs += [sdk_root / "SDKSettings.json", sdk_root / "usr/lib/libSystem.tbd"]
    key = hashlib.sha256(json.dumps([REVISION, sys.platform, versions, sdk_version, str(sdk_root),
                                     [digest(path) for path in inputs]], sort_keys=True).encode()).hexdigest()
    if not keep_intermediates and all((output / name).is_file() for name in (MANIFEST, LIBRARY, INSPECTION, "aot-build.log")):
        saved = json.loads((output / MANIFEST).read_text(encoding="utf-8"))
        if saved.get("buildKey") == key and saved.get("librarySHA256") == digest(output / LIBRARY):
            ios.inspect_macho(ios.read_library(output / LIBRARY), expected_install_name=INSTALL_NAME, required_exports=EXPORTS)
            print("Reusing the validated AOT build.")
            print(json.dumps(saved, indent=2))
            return

    def produce(scratch):
        pe = scratch / "guest.dll"
        lifted = scratch / "lifted"
        generate_pe(clang, coff_linker, pe)
        image_bytes = validate_pe(pe)
        exports = ios.run_tool([recompiler, "exports", pe])
        entry = re.fullmatch(r"metalcity_guest (0x[0-9a-f]+)", exports.strip())
        if not entry or not 0 < int(entry[1], 16) < image_bytes:
            raise ValueError(f"Expected a single PE guest entry export. Found {exports}")
        result = lift_command(recompiler, pe, lifted)
        log = result.stdout + result.stderr
        (output / "aot-build.log").write_text(log, encoding="utf-8")
        if result.returncode or not re.search(r"\b2 functions, 2 lifted, 0 stubbed\b", log):
            raise ValueError(f"Pinned lift failed or changed the fixture contract:\n{log}")
        units = sorted(lifted.glob("tu_*.c"))
        emitted = [*units, *(lifted / name for name in ("rt.h", "table.c", "rt_unit.c"))]
        if len(units) != 1 or any(not item.is_file() or not item.stat().st_size for item in emitted):
            raise ValueError("Recompiler did not emit the required C units and ABI header")
        negative = negative_checks(recompiler, clang, coff_linker, scratch)
        with (output / "aot-build.log").open("a", encoding="utf-8") as file:
            file.write(negative)
        sources = [*units, lifted / "table.c", lifted / "rt_unit.c", ios.FIXTURES / "aot_bridge.c"]
        headers = upstream / "tools/ios/sysroot/usr/include"
        if not (headers / "setjmp.h").is_file():
            raise ValueError("Missing pinned upstream C declarations")
        host_result = "Original PE differential test requires Windows"
        if os.name == "nt":
            host = compile_module(clang, coff_linker, "x86_64-pc-windows-msvc", scratch, lifted,
                                  sources, headers, image_bytes, entry[1], None)
            host_result = ios.run_tool([sys.executable, Path(__file__).resolve(), "compare-host", pe, host])
        module = compile_module(clang, linker, ios.TARGET, scratch, lifted, sources, headers, image_bytes, entry[1], sdk_root)
        data = ios.read_library(module)
        metadata = ios.inspect_macho(data, expected_install_name=INSTALL_NAME, required_exports=EXPORTS)
        report = ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", module])
        if any(symbol.decode() not in report for symbol in EXPORTS):
            raise ValueError("Independent LLVM inspection did not find both AOT exports")
        manifest = {
            "fixture": FIXTURE, "abiVersion": ABI_VERSION, "upstreamRevision": REVISION,
            "host": sys.platform, "targetTriple": ios.TARGET, "tools": versions, "sdkSource": sdk_source,
            "guestSHA256": digest(pe), "guestSourceSHA256": digest(ios.FIXTURES / "aot_guest.s"),
            "generatedSourceBytes": sum(path.stat().st_size for path in emitted),
            "generatedSHA256": {path.name: digest(path) for path in emitted},
            "guestImageBytes": image_bytes, "guestStackBytes": 512, "cpuStateBytes": 656,
            "librarySHA256": hashlib.sha256(data).hexdigest(), "libraryBytes": len(data),
            "hostDifferential": host_result, "buildKey": key, **metadata,
        }
        with (output / "aot-build.log").open("a", encoding="utf-8") as file:
            file.write(f"\n{host_result}\n")
        (scratch / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (scratch / INSPECTION).write_text(report + "\n", encoding="utf-8")
        for name in (LIBRARY, INSPECTION, MANIFEST):
            (scratch / name).replace(output / name)
        print(json.dumps(manifest, indent=2))

    if keep_intermediates:
        scratch = Path(tempfile.mkdtemp(prefix="aot-intermediates-", dir=output))
        print(f"Retaining intermediate files in {scratch}")
        produce(scratch)
    else:
        with tempfile.TemporaryDirectory(prefix="aot-build-", dir=output) as temp:
            produce(Path(temp))


def package(generic, library, manifest, output):
    raw = manifest.read_bytes()
    if len(raw) > 32_768:
        raise ValueError("AOT manifest exceeds the size limit")
    values = json.loads(raw)
    if (not isinstance(values, dict) or values.get("fixture") != FIXTURE or values.get("abiVersion") != ABI_VERSION
            or values.get("upstreamRevision") != REVISION or values.get("host") != "win32"
            or not re.fullmatch(r"[a-f0-9]{64}", str(values.get("guestSHA256")))):
        raise ValueError("Expected the pinned fixture's Windows build manifest and ABI v1")
    return ios.package(generic, library, output, executable_name="MetalCityAOT", bundle_suffix="aot",
                       required_exports=EXPORTS, provenance=values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--upstream", type=Path, default=UPSTREAM)
    build_parser.add_argument("--llvm-bin", type=Path)
    build_parser.add_argument("--sdk-root", type=Path)
    build_parser.add_argument("--output-dir", type=Path, required=True)
    build_parser.add_argument("--keep-intermediates", action="store_true")
    package_parser = commands.add_parser("package")
    for name in ("generic", "library", "manifest", "output"):
        package_parser.add_argument(name, type=Path)
    compare_parser = commands.add_parser("compare-host", help=argparse.SUPPRESS)
    compare_parser.add_argument("guest", type=Path)
    compare_parser.add_argument("lifted", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin,
                  args.sdk_root, keep_intermediates=args.keep_intermediates)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.library, args.manifest, args.output), indent=2))
        else:
            differential_check(args.guest, args.lifted)
    except (ValueError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException, RuntimeError) as error:
        parser.exit(1, f"MetalCity AOT: {error}\n")


if __name__ == "__main__":
    main()
