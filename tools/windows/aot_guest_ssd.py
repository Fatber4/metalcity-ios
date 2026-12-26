"""Build and validate the synthetic guest SSD diagnostic on Windows."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

import aot_fixture as aot
import aot_runtime as runtime
import ios_toolchain as ios
import large_stream_data

FRAMEWORK = "MetalCityGuestSSD"
LIBRARY = "metalcity_guest_ssd.dylib"
MANIFEST = "guest-ssd-build-manifest.json"
FIXTURE = "metalcity-guest-ssd-v1"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_guest_ssd_version", b"_metalcity_guest_ssd_run")
APP_MARKER = b"Frameworks/MetalCityGuestSSD.framework/MetalCityGuestSSD"
HEADER = aot.ROOT / "SSDProbe/Sources/GuestSSDProbeABI.h"
SIZE = 12296


def fixture_bytes():
    return bytes((i * 13 + (i >> 12) * 29 + 7) & 255 for i in range(SIZE))


class Read(c.Structure):
    _fields_ = [("offset", c.c_uint64), ("elapsed", c.c_uint64)] + [
        (name, c.c_uint32) for name in ("requested", "actual", "status", "checksum")
    ]


class Report(c.Structure):
    _fields_ = [(name, c.c_uint64) for name in ("size", "disk", "cache", "elapsed")] + [
        (name, c.c_uint32) for name in (
            "calls", "opened", "closed", "hits", "misses", "evictions", "peak", "resident",
            "temporary", "allocation", "count", "checksums", "guest", "terminal", "cleanup",
            "live_handles", "live_allocations",
        )
    ] + [("reads", Read * 12)]


Open = c.CFUNCTYPE(c.c_uint32, c.c_void_p, c.POINTER(c.c_uint64))
Status = c.CFUNCTYPE(c.c_uint32, c.c_void_p)
ReadAt = c.CFUNCTYPE(c.c_uint32, c.c_void_p, c.c_uint64, c.POINTER(c.c_uint8), c.c_uint32, c.POINTER(c.c_uint32))
Now = c.CFUNCTYPE(c.c_uint64, c.c_void_p)


class Host(c.Structure):
    _fields_ = [("context", c.c_void_p), ("open", Open), ("validate", Status), ("read", ReadAt),
                ("close", Status), ("now", Now)]


def check(condition, message):
    if not condition:
        raise ValueError(message)


class FileBackend:
    def __init__(self, path, fault):
        self.file = None
        self.closed = 0
        self.reads = 0
        self.validations = 0

        @Open
        def open_file(_, size):
            if fault in ("missing", "permission", "unplug-before"):
                return {"missing": 5, "permission": 9, "unplug-before": 8}[fault]
            self.file = path.open("rb")
            size[0] = os.fstat(self.file.fileno()).st_size
            return 0

        @Status
        def validate(_):
            self.validations += 1
            if fault == "cancel" and self.reads:
                return 11
            if fault == "changed" and self.reads:
                return 10
            if fault == "permission-during" and self.reads:
                return 9
            if fault == "unplug-before-hit" and self.validations == 3:
                return 8
            return 0

        @ReadAt
        def read(_, offset, buffer, length, actual):
            self.reads += 1
            if fault == "unplug-during":
                return 8
            self.file.seek(offset)
            data = self.file.read(length - int(fault == "short"))
            c.memmove(buffer, data, len(data))
            actual[0] = len(data)
            return 0

        @Status
        def close(_):
            self.file.close()
            self.closed += 1
            return 8 if fault == "close" else 0

        self.host = Host(None, open_file, validate, read, close, Now(lambda _: time.monotonic_ns()))


def rows(report):
    return [(v.offset, v.requested, v.actual, v.status, v.checksum) for v in report.reads[:report.count]]


class StreamConfig(c.Structure):
    _fields_ = [("budget", c.c_uint64), ("duration", c.c_uint64), ("length", c.c_uint32),
                ("seed", c.c_uint32), ("blocks", c.c_uint32)]


class StreamReport(c.Structure):
    _fields_ = [("io", Report)] + [(name, c.c_uint64) for name in (
        "requested", "returned", "above", "provider", "lookup", "latency_total",
        "latency_min", "latency_max", "failed_offset"
    )] + [(name, c.c_uint32) for name in (
        "completed", "verified", "crossings", "stop", "expected", "actual"
    )] + [("expected_trace", c.c_uint32 * 12)]


def exercise_large(lifted, scratch):
    run = c.WinDLL(str(lifted)).metalcity_guest_ssd_stream
    run.argtypes = [c.POINTER(Host), c.POINTER(StreamConfig), c.POINTER(StreamReport)]
    run.restype = c.c_int32
    size = large_stream_data.DEFAULT_SIZE
    blocks_read = set()
    for fault in (0, 5, 8, 9, 10, 11, 99):
        hits = 0
        closes = 0

        @Open
        def open_file(_, result):
            result[0] = size
            return fault if fault in (5, 9) else 0

        @Status
        def validate(_):
            return fault if hits == 2 and fault in (10, 11) else 0

        @ReadAt
        def read(_, offset, buffer, length, actual):
            nonlocal hits
            hits += 1
            if hits == 2 and fault == 8:
                return 8
            data = large_stream_data.expected(offset, length)
            if not fault:
                blocks_read.add((offset, length))
            if fault == 99:
                data = bytes([data[0] ^ 1]) + data[1:]
            c.memmove(buffer, data, length)
            actual[0] = length
            return 0

        @Status
        def close(_):
            nonlocal closes
            closes += 1
            return 0

        host = Host(None, open_file, validate, read, close, Now(lambda _: time.monotonic_ns()))
        for blocks in ((1, 2) if fault == 0 else (2,)):
            hits = closes = 0
            config = StreamConfig(64 << 10, 5_000_000_000, 1024, 17, blocks)
            report = StreamReport()
            status = run(c.byref(host), c.byref(config), c.byref(report))
            io = report.io
            check(io.live_handles == io.live_allocations == io.resident == 0 and io.closed == closes,
                  "Streaming leaked resources")
            if fault:
                check(status != 0 and (io.terminal == fault or (
                    fault == 99 and report.completed == 1 and report.verified == 0
                )), f"Streaming fault {fault} not caught (status {status}, actual {io.terminal})")
            else:
                check(status == 0 and report.verified == report.completed == 64 and report.stop == 1 and
                      report.crossings == 1 and report.above > 0 and io.evictions > 0 and io.hits > 0 and
                      io.peak == blocks * 4096 and io.opened == io.closed == 1,
                      f"Streaming checks failed, status {status}, reads {report.completed}, guest {io.guest}")
                for offset, _, actual, _, checksum in rows(io):
                    data = large_stream_data.expected(offset, actual)
                    expected = sum(int.from_bytes(data[i:i + 4], "little") for i in range(0, actual, 4))
                    check(checksum == expected & 0xFFFFFFFF, f"Wrong guest checksum at {offset}")
    print("PASS: actual lifted guest crossed 4 GiB, matched seeded data and enforced both cache limits")
    print("PASS: injected missing, disconnect, permission, mutation, cancellation and corrupted-data failures")
    # Materialize only the known cache-miss windows on NTFS, then replay through real file seeks.
    import msvcrt
    from ctypes import wintypes

    sparse = scratch / "large-stream-sparse.bin"
    with sparse.open("xb") as file:
        control = c.WinDLL("kernel32", use_last_error=True).DeviceIoControl
        control.argtypes = [wintypes.HANDLE, wintypes.DWORD, c.c_void_p, wintypes.DWORD,
                            c.c_void_p, wintypes.DWORD, c.POINTER(wintypes.DWORD), c.c_void_p]
        control.restype = wintypes.BOOL
        count = wintypes.DWORD()
        sparse_ok = control(msvcrt.get_osfhandle(file.fileno()), 0x900C4, None, 0, None, 0, c.byref(count), None)
        if sparse_ok:
            file.truncate(size)
            for offset, length in sorted(blocks_read):
                file.seek(offset)
                file.write(large_stream_data.expected(offset, length))
    if not sparse_ok:
        print("NOT RUN: sparse file replay requires filesystem sparse-file support")
        return
    backend = FileBackend(sparse, None)
    report = StreamReport()
    config = StreamConfig(64 << 10, 5_000_000_000, 1024, 17, 2)
    check(run(c.byref(backend.host), c.byref(config), c.byref(report)) == 0 and
          report.verified == 64 and report.crossings == 1 and backend.closed == 1,
          "Real sparse file replay failed")
    print("PASS: lifted guest read actual sparse-file bytes across 4 GiB")


def verify_success(report, blocks):
    offsets = [(0, 8), (4094, 8), (0, 8), (8192, 8), (12292, 4), (4294967313, 0)]
    data = fixture_bytes()
    expected = [(offset, 8, length, 0, sum(data[offset:offset + length])) for offset, length in offsets]
    expected += [(0, 257, 0, 3, 0), (2**64 - 1, 8, 0, 12, 0), (0, 8, 0, 2, 0),
                 (0, 8, 0, 3, 0), (0, 8, 0, 4, 0)]
    check(rows(report) == expected, f"Unexpected guest trace: {rows(report)}")
    check((report.size, report.opened, report.closed, report.guest, report.checksums) == (SIZE, 1, 1, 0, 6),
          "Guest results or cleanup incorrect")
    check((report.resident, report.live_handles, report.live_allocations) == (0, 0, 0), "Resources left live")
    stats = (report.hits, report.misses, report.evictions, report.disk, report.cache, report.peak)
    check(stats == ((2, 4, 2, SIZE, 10, 8192) if blocks == 2 else (1, 5, 4, SIZE + 4096, 2, 4096)),
          f"Unexpected cache stats for {blocks} blocks: {stats}")


def exercise(lifted, native, provider, scratch):
    path = scratch / "metalcity-ssd-test.bin"
    path.write_bytes(fixture_bytes())
    module = c.WinDLL(str(lifted))
    module.metalcity_guest_ssd_version.restype = c.c_uint32
    check(module.metalcity_guest_ssd_version() == 1, "Runtime ABI mismatch")
    run = module.metalcity_guest_ssd_run
    run.argtypes = [c.POINTER(Host), c.c_uint32, c.POINTER(Report)]
    run.restype = c.c_int32
    with os.add_dll_directory(str(provider.parent)):
        library = c.WinDLL(str(provider))
        guest = c.WinDLL(str(native)).guest_ssd
        guest.argtypes, guest.restype = [], c.c_uint32
        library.guest_ssd_prepare.argtypes = [c.POINTER(Host), c.c_uint32, c.POINTER(Report)]
        library.guest_ssd_prepare.restype = library.guest_ssd_finish.restype = None
        for blocks in (1, 2):
            native_report, translated = Report(), Report()
            reference = FileBackend(path, None)
            library.guest_ssd_prepare(c.byref(reference.host), blocks, c.byref(native_report))
            native_report.guest = guest()
            library.guest_ssd_finish()
            backend = FileBackend(path, None)
            check(run(c.byref(backend.host), blocks, c.byref(translated)) == 0,
                  f"Lifted guest failed with {blocks} blocks: {rows(translated)}")
            for report in (native_report, translated):
                verify_success(report, blocks)
            check(rows(native_report) == rows(translated) and native_report.calls == translated.calls,
                  "Native and lifted guest differ")
            check(reference.closed == backend.closed == 1, "File backend close count differs")
    print("PASS: native x86-64 and lifted guest match at both cache limits, six checksums and six rejected requests")
    for fault, status in (("missing", 5), ("permission", 9), ("unplug-before", 8), ("unplug-during", 8),
                          ("cancel", 11), ("changed", 10), ("permission-during", 9), ("short", 10),
                          ("unplug-before-hit", 8), ("close", 8)):
        report = Report()
        backend = FileBackend(path, fault)
        expected_close = int(fault not in ("missing", "permission", "unplug-before"))
        check(run(c.byref(backend.host), 2, c.byref(report)) == 3 and
              (report.cleanup if fault == "close" else report.terminal) == status and
              (report.live_handles, report.live_allocations, report.resident) == (0, 0, 0) and
              report.opened == report.closed == backend.closed == expected_close and
              (fault == "close" or sum(row.actual for row in report.reads) == (8 if fault == "unplug-before-hit" else 0)),
              f"Fault {fault}: wrong status or incomplete cleanup")
        print(f"PASS: injected {fault}, status {status}, cleaned up")


def build(output, upstream, llvm, sdk, keep, large=False):
    check(os.name == "nt", "Windows x64 is required")
    output.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="guest-ssd-", dir=output))
    log_path = output / "guest-ssd-build.log"
    log_path.write_text("", encoding="utf-8")
    framework, exports, fixture_id = build_identity(large)
    assembly = "guest_large_stream.s" if large else "guest_ssd.s"
    install = f"@rpath/{framework}.framework/{framework}"
    for name in (LIBRARY, MANIFEST):
        (output / name).unlink(missing_ok=True)
    try:
        clang, linker, objdump, _ = ios.get_toolchain(llvm)
        coff = ios.find_tool("lld-link", llvm)
        recomp = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
        headers = upstream / "tools/ios/sysroot/usr/include"
        fixture = ios.FIXTURES
        provider, pe, obj = scratch / "metalcity_guest_file.dll", scratch / "guest.dll", scratch / "guest.obj"
        imports = scratch / "guest-file.lib"
        services = [fixture / "guest_ssd_service.c", fixture / "system_test_services.c"]
        provider_objects = []
        for source in [fixture / "guest_ssd_native.c", *services]:
            target = scratch / (source.stem + ".obj")
            ios.run_tool([clang, f"--target={runtime.WINDOWS}", "-O2", "-ffreestanding", "-isystem", headers,
                          "-I", HEADER.parent, "-c", source, "-o", target])
            provider_objects.append(target)
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", f"/out:{provider}",
                      f"/implib:{imports}", *provider_objects])
        ios.run_tool([clang, f"--target={runtime.WINDOWS}", "-c", fixture / assembly, "-o", obj])
        ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", "/export:guest_ssd",
                      f"/out:{pe}", obj, imports])
        image, spans, directories, preferred, _ = runtime.map_fixture_image(pe)
        module, symbol, iat = runtime.named_import(image, spans, directories)
        check((module, symbol) == ("metalcity_guest_file.dll", "metalcity_guest_file_call"), "Unexpected PE import")
        inspection = ios.run_tool([objdump, "--private-headers", "-d", pe])
        (output / "guest-ssd-pe.txt").write_text(inspection, encoding="utf-8")
        call_count = len(re.findall(rf"callq\s+\*[^\n]*\(%rip\)\s+# 0x{preferred + iat:x}\b", inspection))
        lifted = scratch / "lifted"
        result = aot.lift_command(recomp, pe, lifted)
        log_path.write_text(result.stdout + result.stderr, encoding="utf-8")
        check(result.returncode == 0 and "1 functions, 1 lifted, 0 stubbed" in result.stdout + result.stderr,
              f"Recompiler failed. See {log_path}")
        match = re.fullmatch(r"guest_ssd (0x[0-9a-f]+)", ios.run_tool([recomp, "exports", pe]).strip())
        check(match is not None, "Unexpected PE export")
        constants = {"IMAGE_BYTES": len(image), "IAT_RVA": iat, "ENTRY_RVA": int(match[1], 16),
                     "TEXT_RVA": spans[b".text"][0], "TEXT_BYTES": spans[b".text"][1]}
        definitions = "".join(f"#define SSD_{key} {value}u\n" for key, value in constants.items())
        data = ",".join(f"[{i}]={v}" for i, v in enumerate(image) if v)
        (scratch / "guest_ssd_image.h").write_text(
            definitions + f"static const u8 ssd_pe_image[SSD_IMAGE_BYTES] = {{{data}}};\n", encoding="utf-8")
        unit, = lifted.glob("tu_*.c")
        code = unit.read_text(encoding="utf-8")
        check(call_count > 0 and code.count("rt_dispatch(c, t)") == call_count and code.count('#include "rt.h"') == 1,
              "Unexpected generated file import structure")
        checked = scratch / "checked.c"
        checked.write_text(code.replace('#include "rt.h"', '#include "system_guest_checked.h"'), encoding="utf-8")
        sources = [checked, lifted / "table.c", lifted / "rt_unit.c", fixture / "guest_ssd_bridge.c", *services]
        host = runtime.compile_module(clang, coff, runtime.WINDOWS, scratch, lifted, sources, None, headers,
                                      bridge_header=HEADER)
        # Run the differential in a separate process so a translated guest trap fails the build cleanly.
        command = [sys.executable, Path(__file__).resolve(), "exercise", host, pe, provider, scratch]
        if large:
            command.append("--large")
        evidence = ios.run_tool(command)
        with log_path.open("a", encoding="utf-8") as file:
            file.write(evidence + "\n")
        print(evidence)
        device = runtime.compile_module(clang, linker, ios.TARGET, scratch, lifted, sources, sdk, headers,
                                        library=LIBRARY, install_name=install, exports=exports, bridge_header=HEADER)
        metadata = ios.inspect_macho(ios.read_library(device), expected_install_name=install, required_exports=exports)
        (output / "guest-ssd-macho.txt").write_text(
            ios.run_tool([objdump, "--macho", "--private-headers", "--exports-trie", device]), encoding="utf-8")
        source_inputs = [Path(__file__), HEADER, *sources[3:], *(fixture / name for name in (
            assembly, "guest_ssd_native.c", "guest_ssd_service.h", "system_test_services.h",
            "system_guest_checked.h", "aot_host_memory.h", "libSystem-aot-interface.tbd"))]
        manifest = {"fixture": fixture_id, "abiVersion": 1, "host": "win32", "upstreamRevision": aot.REVISION,
                    "guestSHA256": aot.digest(pe), "generatedSHA256": aot.digest(unit),
                    "librarySHA256": aot.digest(device), "libraryBytes": device.stat().st_size,
                    "sourceSHA256": {p.name: aot.digest(p) for p in source_inputs},
                    "import": f"{module}!{symbol}", "importSignature": "u64(u64,u64,u64,u64)",
                    "hostDifferential": evidence, **metadata}
        device.replace(output / LIBRARY)
        (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    except Exception as error:
        with log_path.open("a", encoding="utf-8") as file:
            file.write(str(error) + "\n")
        raise
    finally:
        if not keep:
            shutil.rmtree(scratch)


def build_identity(large):
    if large:
        return "MetalCityLargeStream", (EXPORTS[0], b"_metalcity_guest_ssd_stream"), "metalcity-large-stream-v1"
    return FRAMEWORK, EXPORTS, FIXTURE


def package_guest(generic, library, manifest, output, large=False, game_folder=None):
    framework, exports, fixture_id = build_identity(large)
    provenance = json.loads(manifest.read_text(encoding="utf-8"))
    check((provenance.get("fixture"), provenance.get("abiVersion"), provenance.get("host"),
           provenance.get("upstreamRevision")) == (fixture_id, 1, "win32", aot.REVISION), "Unexpected SSD manifest")
    marker = f"Frameworks/{framework}.framework/{framework}".encode()
    runtime = None
    if game_folder is not None:
        runtime = {
            "schemaVersion": 3 if large else 2,
            "kind": "synthetic-guest-streaming" if large else "synthetic-guest-ssd",
            "gameID": "MetalCity.SyntheticXboxGame",
            "runtimeABI": 1,
            "entryPoint": exports[1].decode().removeprefix("_"),
            "requiredCapabilities": ["embedded-arm64", "bounded-guest-memory", "guest-ssd-file-v1"],
            "assetFile": large_stream_data.FILENAME if large else "metalcity-ssd-test.bin",
        }
        if large:
            file_import = "metalcity_guest_file.dll!metalcity_guest_file_call"
            check((provenance.get("import"), provenance.get("importSignature")) ==
                  (file_import, "u64(u64,u64,u64,u64)"), "Streaming import provenance mismatch")
            runtime["requiredCapabilities"].extend(["file-offsets-64", "bounded-block-cache", "guest-streaming-v1"])
            runtime["requiredImports"] = [file_import]
            runtime["minimumAssetBytes"] = large_stream_data.MIN_SIZE
        marker = runtime["kind"].encode()
    return ios.package(generic, library, output, executable_name=framework, bundle_suffix="large-stream" if large else "guest-ssd",
                       required_exports=exports, provenance=provenance, required_app_marker=marker,
                       game_folder=game_folder, prepared_runtime=runtime)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compiler = sub.add_parser("build")
    compiler.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    compiler.add_argument("--llvm-bin", type=Path)
    compiler.add_argument("--sdk-root", type=Path)
    compiler.add_argument("--output-dir", type=Path, required=True)
    compiler.add_argument("--keep-intermediates", action="store_true")
    fixture = sub.add_parser("make-file")
    fixture.add_argument("directory", type=Path)
    package = sub.add_parser("package")
    for name in ("generic", "library", "manifest", "output"):
        package.add_argument(name, type=Path)
    package.add_argument("--game-folder", type=Path, help="Synthetic AppX folder for a prepared launcher IPA")
    differential = sub.add_parser("exercise")
    for name in ("lifted", "native", "provider", "scratch"):
        differential.add_argument(name, type=Path)
    for subcommand in (compiler, package, differential):
        subcommand.add_argument("--large", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        build(args.output_dir.resolve(), args.upstream.resolve(), args.llvm_bin, args.sdk_root, args.keep_intermediates, args.large)
    elif args.command == "exercise":
        if args.large:
            exercise_large(args.lifted, args.scratch)
        else:
            exercise(args.lifted, args.native, args.provider, args.scratch)
    elif args.command == "make-file":
        output = args.directory / "metalcity-ssd-test.bin"
        with output.open("xb") as file:
            file.write(fixture_bytes())
        print(f"{output}: {SIZE} bytes, SHA-256 {aot.digest(output)}")
    else:
        print(json.dumps(package_guest(args.generic, args.library, args.manifest, args.output, args.large, args.game_folder), indent=2))


if __name__ == "__main__":
    main()
