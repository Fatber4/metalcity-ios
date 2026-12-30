import ctypes
import json
import math
from io import BytesIO
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from analyze_title import inspect_module, PE
import aot_fixture as aot
import aot_multimodule as multi
import ios_toolchain as ios
from title_aot import Experiment, MAX_IMAGE, run, select_module
from title_executable import HOOK_SLICE_LIMIT, allocation_hook_slice, function_at, image_layout
from title_import_resolver import ImportResolver
from title_unwind_metadata import audit_unwind_metadata
import title_inspection
from test_ios_toolchain import sample_macho


def module(path, code=4096, image=32768, tls=False):
    return dict(path=path, imageSize=image, architecture="x86-64", tls=tls, exports=[], imports=[],
                relocations={}, exceptionDirectoryBytes=0, delayImportsPresent=False,
                iatDirectoryBytes=0, entryRVA="0x1000",
                sections=[dict(flags=0x60000000, rawSize=code, virtualSize=code)])


class AnalysisTests(unittest.TestCase):
    def test_allocator_slice_keeps_validated_frontiers_when_next_is_too_large(self):
        fake_pe = SimpleNamespace(base=0x10000, at=lambda *_: (0x11000, 0x12000),
                                  contains_section=lambda rva, *_: 0x1000 <= rva <= 0x4000)
        export = {"names": ["__XMemAllocationHooks__"], "rva": 0x3000, "forwarded": False}
        bodies = {
            0x1000: "f_1001(c);", 0x2000: "rt_dispatch(c, target);",
            0x1001: "f_1002(c);", 0x1002: "f_1003(c);",
            0x1003: "".join(f"f_{value:x}(c);" for value in range(0x1010, 0x1010 + HOOK_SLICE_LIMIT)),
        }
        with patch("title_executable.entry_sources",
                   side_effect=lambda _, roots: {root: bodies[root] for root in roots}):
            plan, selected = allocation_hook_slice(fake_pe, [export], Path("private"))
        self.assertEqual(selected, bodies)
        self.assertEqual(plan["checkedTargets"], 2)
        self.assertEqual(plan["checkedDirectCallees"], 3)
        self.assertEqual(plan["directTargetsOutsideSlice"], HOOK_SLICE_LIMIT)
        self.assertEqual(plan["targetsWithDynamicDispatch"], 1)
        self.assertEqual(plan["directCoverageBlocker"], "next complete frontier exceeds the checked slice limit")

    @unittest.skipUnless(os.name == "nt", "uses the Windows file host")
    def test_startup_file_host_confirms_descriptor_and_detects_changes(self):
        from title_group_reference import file_host

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            path = root / "fixture.bin"
            path.write_bytes(b"fixture")
            host, live = file_host(root)
            size = ctypes.c_uint64()
            self.assertEqual(host.open(None, 0, b"fixture.bin", ctypes.byref(size)), 0)
            try:
                data = ctypes.create_string_buffer(3)
                actual = ctypes.c_uint32()
                self.assertEqual(size.value, 7)
                self.assertEqual(host.read(None, 0, 4, data, 3, ctypes.byref(actual)), 0)
                self.assertEqual(data.raw, b"ure")
                with path.open("ab") as stream:
                    stream.write(b"more")
                self.assertEqual(host.read(None, 0, 0, data, 3, ctypes.byref(actual)), 30)
            finally:
                self.assertEqual(host.close(None, 0), 0)
            self.assertFalse(live)
            self.assertEqual(host.open(None, 1, b"NUL.txt", ctypes.byref(size)), 5)

    def test_executable_layout_checks_virtual_extent_and_raw_file_range(self):
        executable = SimpleNamespace(headers=512, size=8192, image_size=16384, sections=[
            dict(rva=4096, rawOffset=512, rawSize=3072, virtualSize=4096, flags=0x60000000),
            dict(rva=8192, rawOffset=0, rawSize=0, virtualSize=4096, flags=0xc0000000),
        ])
        sections, copy_ranges = image_layout(executable)
        self.assertEqual(sections, [(4096, 4096, 0x60000000), (8192, 4096, 0xc0000000)])
        self.assertEqual(copy_ranges, [(0, 0, 512), (4096, 512, 3072)])
        executable.sections[1]["rva"] = 8191
        with self.assertRaisesRegex(ValueError, "overlaps"):
            image_layout(executable)
        executable.sections[1]["rva"] = 8192
        executable.sections[0]["rawOffset"] = 7000
        with self.assertRaisesRegex(ValueError, "backing"):
            image_layout(executable)

    def test_executable_root_extraction_stops_at_the_definition_boundary(self):
        root = b'void f_a(Cpu *c) { if (c) { log("}"); /* { */ f_b(c); } }'
        self.assertEqual(function_at(root + b'\nvoid f_b(Cpu *c) {}', 0), root.decode())
        with self.assertRaisesRegex(ValueError, "Unterminated"):
            function_at(root[:-1], 0)

    def test_unwind_metadata_counts_handlers_and_checks_chains(self):
        image = bytearray(256)
        sections = [(16, 48, 0x60000000), (64, 128, 0x40000000)]
        struct.pack_into("<III", image, 64, 16, 24, 96)
        struct.pack_into("<III", image, 76, 24, 32, 112)
        image[96:104] = bytes([9, 1, 1, 0, 1, 0x32, 0, 0])  # EH, ALLOC_SMALL
        struct.pack_into("<I", image, 104, 40)
        image[112] = 33  # CHAININFO
        struct.pack_into("<III", image, 116, 16, 24, 96)
        report = audit_unwind_metadata(image, sections, 64, 24, [40])
        self.assertEqual(report["errors"], {})
        self.assertEqual(report["runtimeFunctionCount"], 2)
        self.assertEqual(report["chainedRecordCount"], 1)
        self.assertEqual(report["liftedLanguageHandlerCount"], 1)
        self.assertEqual(report["opcodes"], {2: 1})
        self.assertFalse(report["dispatchTested"])
        struct.pack_into("<I", image, 124, 112)
        report = audit_unwind_metadata(image, sections, 64, 24, [])
        self.assertEqual(report["errors"], {"cyclic chained unwind record": 1})
        image[101] = 0x11  # ALLOC_LARGE with two missing operand slots
        report = audit_unwind_metadata(image, sections, 64, 12, [])
        self.assertEqual(report["errors"], {"truncated unwind operation": 1})

    def test_initialization_plan_uses_lifted_entry_and_dependency_order(self):
        primary = dict(selected=dict(path="primary.dll", entryRVA="0x1000", tls=False,
                                     exceptionBytes=12, delayImportsPresent=False),
                       imports=[dict(module="DEP.DLL")])
        dependency = dict(selected=dict(path="dep.dll", entryRVA="0x2000", tls=True,
                                        exceptionBytes=0, delayImportsPresent=True), imports=[])
        plan = title_inspection.initialization_plan((primary, [0x1000]), (dependency, []))
        self.assertEqual(plan["order"], ["dependency", "primary"])
        self.assertTrue(plan["modules"]["primary"]["entryPointLifted"])
        self.assertFalse(plan["modules"]["dependency"]["entryPointLifted"])
        self.assertTrue(plan["modules"]["dependency"]["tls"])
        self.assertTrue(plan["modules"]["dependency"]["delayImportsPresent"])
        dependency["imports"] = [dict(module="primary.dll")]
        cycle = title_inspection.initialization_plan((primary, [0x1000]), (dependency, [0x2000]))
        self.assertTrue(cycle["cycle"])
        self.assertEqual(cycle["order"], [])

    def test_inventory_deduplicates_names_within_exact_contract(self):
        symbol = "GetCurrentThreadId"
        contract = "api-ms-win-core-processthreads-l1-1-0.dll"
        row = dict(module=contract, function=symbol, iatRVA=0x1000,
                   resolution=dict(status="API-set mapping unverified"),
                   bindingStatus="unresolved", remainingBlocker="no thread context")
        report = dict(identity="test", imports=[row], dependencyImports=[
            dict(row, module=contract.upper(), iatRVA=0x2000),
            dict(row, module="api-ms-win-core-processthreads-l1-1-1.dll", iatRVA=0x2008),
        ])
        with tempfile.TemporaryDirectory() as upstream:
            inventory = title_inspection.inventory_missing(report, Path(upstream))
        self.assertEqual((inventory["unresolvedSlots"], inventory["uniqueImports"]), (3, 2))
        supported, unsupported = inventory["implementations"]
        self.assertEqual(supported["approach"], "adapter implemented")
        self.assertEqual([row["module"] for row in supported["requests"]], ["primary", "dependency"])
        self.assertIsNone(unsupported["provider"])

    def test_import_adapter_requires_exact_module_and_named_signature(self):
        cases = [
            ("VCRUNTIME140.dll", "memcpy", "local export candidate", "bounded memcpy adapter"),
            ("VCRUNTIME140.dll", "Memcpy", "missing symbol", "missing symbol"),
            ("VCRUNTIME140.dll", "#61", "local export candidate", "provider not registered with verified ABI"),
            ("other.dll", "memcpy", "missing dependency", "missing dependency"),
            ("api-ms-win-crt-string-l1-1-0.dll", "memcpy", "API-set mapping unverified", "Xbox API-set mapping unverified"),
            ("api-ms-win-core-profile-l1-1-0.dll", "QueryPerformanceCounter", "API-set mapping unverified", "bounded Win32 provider"),
            ("api-ms-win-core-profile-l9-1-0.dll", "QueryPerformanceCounter", "API-set mapping unverified", "Xbox API-set mapping unverified"),
            ("api-ms-win-core-processthreads-l1-1-0.dll", "GetCurrentThreadId", "API-set mapping unverified", "bounded HLE provider"),
            ("api-ms-win-core-processthreads-l1-1-1.dll", "GetCurrentThreadId", "API-set mapping unverified", "Xbox API-set mapping unverified"),
        ]
        for library, symbol, status, expected in cases:
            with self.subTest(library=library, symbol=symbol):
                row = dict(module=library, function=symbol, resolution=dict(status=status))
                self.assertEqual(title_inspection.import_support(row), expected)

    def test_selects_small_reachable_module_without_tls(self):
        names = ["large.exe", "tls.dll", "small.dll", "unreachable.dll"]
        modules = [module(names[0], image=MAX_IMAGE + 1), module(names[1], code=512, tls=True),
                   module(names[2]), module(names[3], code=256)]
        graph = {"modules": [dict(path=name, depth=min(i, 1)) for i, name in enumerate(names[:3])]}
        chosen, _, _, candidates = select_module(modules, graph)
        self.assertEqual(chosen["path"], "small.dll")
        self.assertEqual(len(candidates), 3)
        self.assertEqual(select_module(modules, graph, "TLS.dll")[0]["path"], "tls.dll")
        with self.assertRaisesRegex(ValueError, "No matching reachable module"):
            select_module(modules, graph, "large.exe")

    def test_timeout_terminates_tool_and_records_status(self):
        with tempfile.TemporaryDirectory() as directory:
            experiment = Experiment(Path(directory), 1)
            with self.assertRaises(subprocess.TimeoutExpired):
                experiment.command("lift", "lift", [sys.executable, "-c", "import time; time.sleep(20)"])
            experiment.save()
            report = json.loads((Path(directory) / "report.json").read_text())
            self.assertEqual(report["schemaVersion"], 1)
            self.assertEqual(report["stages"]["lift"]["status"], "failed")
            self.assertIsNotNone(report["stages"]["lift"]["commands"][0]["exitCode"])
            self.assertEqual(report["stages"]["compile"]["status"], "not-run")

    def test_stale_input_stops_before_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            image = output / "changed.dll"
            image.write_bytes(b"changed")
            experiment = Experiment(output, 10)
            self.assertFalse(run(experiment, image, {"sha256": "0" * 64}, None, None, None, None))
            self.assertIn("Regenerate", experiment.report["error"])
            self.assertEqual(experiment.report["stages"]["discovery"]["status"], "not-run")


@unittest.skipUnless(os.environ.get("METALCITY_TEST_TITLE_AOT") == "1", "requires the pinned AOT build job")
class PinnedToolchainTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "uses native Win64 UCRT varargs")
    def test_native_secure_format_contract(self):
        ucrt = ctypes.CDLL("ucrtbase.dll", winmode=0x800)
        formatter = getattr(ucrt, "__stdio_common_vsprintf_s")
        formatter.argtypes = [ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t,
                              ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p]
        formatter.restype = ctypes.c_int
        errno = ucrt._errno
        errno.restype = ctypes.POINTER(ctypes.c_int)
        install = ucrt._set_thread_local_invalid_parameter_handler
        install.argtypes, install.restype = [ctypes.c_void_p], ctypes.c_void_p
        calls = []
        callback = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_uint, ctypes.c_size_t)(lambda *_: calls.append(True))
        previous = install(callback)
        saved = errno()[0]
        text = ctypes.create_string_buffer(b"guest")
        args = (ctypes.c_uint64 * 3)(0xABCDEF01FFFFFFF9, 0x4004000000000000, ctypes.addressof(text))
        try:
            for fmt, capacity, expected, code, output, invalid_calls in (
                (b"%ld %.1f %s", 32, 12, 0, b"-7 2.5 guest", 0),
                (b"%ld %.1f", 4, -1, 34, b"", 1),
                (b"%n", 32, -1, 22, b"", 1),
                (None, 32, -1, 22, b"", 1),
            ):
                with self.subTest(format=fmt, capacity=capacity):
                    dest = ctypes.create_string_buffer(capacity)
                    calls.clear()
                    errno()[0] = 0
                    result = formatter(0, dest, capacity, fmt, None, args)
                    self.assertEqual((result, errno()[0], dest.value, len(calls)),
                                     (expected, code, output, invalid_calls))
        finally:
            install(previous)
            errno()[0] = saved

    @unittest.skipUnless(os.name == "nt", "uses native Win64 UCRT filters")
    def test_native_dll_exception_filter_default_policy(self):
        class ExceptionPointers(ctypes.Structure):
            _fields_ = [("record", ctypes.c_void_p), ("context", ctypes.c_void_p)]

        ucrt = ctypes.CDLL("ucrtbase.dll", winmode=0x800)
        handler = ucrt._seh_filter_dll
        handler.argtypes = [ctypes.c_uint32, ctypes.POINTER(ExceptionPointers)]
        handler.restype = ctypes.c_int
        record = (ctypes.c_uint32 * 38)()
        context = (ctypes.c_uint64 * 154)()
        pointers = ExceptionPointers(ctypes.addressof(record), ctypes.addressof(context))
        for code in (0xC0000005, 0xC000001D, 0xE06D7363, 0xC0000094, 0x80000003, 0xC000008E):
            with self.subTest(code=hex(code)):
                record[0] = code
                self.assertEqual(handler(code, ctypes.byref(pointers)), 0)

    def test_pinned_secure_format_uses_checked_guest_ranges(self):
        from title_secure_format import prepare_printf

        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        aot.verify_upstream(upstream)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepare_printf(upstream, root / "printf_engine.rs")
            source, executable = root / "secure_format.rs", root / "secure_format.exe"
            source.write_text(
                "#![allow(dead_code)]\nmod printf_engine;\n" + "".join(
                    f"#[path = {json.dumps(path.as_posix())}] mod {name};\n"
                    for name, path in {
                        "checked_printf": ios.FIXTURES / "title_checked_printf.rs",
                        "checked_runtime": ios.FIXTURES / "title_checked_runtime.rs",
                        "checked_unwind": ios.FIXTURES / "title_checked_unwind.rs",
                        "context": upstream / "crates/baremetal-loader/src/native/seh/context.rs",
                        "unwind": upstream / "crates/baremetal-loader/src/native/seh/unwind.rs",
                    }.items()
                ), encoding="utf-8",
            )
            linker = os.environ.get("CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER")
            ios.run_tool(["rustc", "+1.98.1", "--edition=2024", "--test",
                          *(["-C", f"linker={linker}"] if linker else []), source, "-o", executable])
            completed = subprocess.run([executable], capture_output=True, timeout=15)
            self.assertEqual(completed.returncode, 0, completed.stdout.decode(errors="replace"))
            self.assertIn(b"9 passed", completed.stdout)

    @unittest.skipUnless(os.name == "nt", "uses native Win64 RtlVirtualUnwind")
    def test_pinned_unwinder_against_synthetic_metadata(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        seh = upstream / "crates/baremetal-loader/src/native/seh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, executable = root / "unwind.rs", root / "unwind.exe"
            source.write_text(
                "#![allow(dead_code)]\n" + "".join(
                    f"#[path = {json.dumps(path.as_posix())}] mod {path.stem};\n"
                    for path in (seh / "context.rs", seh / "unwind.rs")
                ) + f"#[path = {json.dumps((ios.FIXTURES / 'title_checked_unwind.rs').as_posix())}] mod checked_unwind;\n"
                + f"include!({json.dumps((ios.FIXTURES / 'title_unwind_reference.rs').as_posix())});\n",
                encoding="utf-8")
            linker = os.environ.get("CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER")
            ios.run_tool(["rustc", "--edition=2024", "--test",
                          *(["-C", f"linker={linker}"] if linker else []), source, "-o", executable])
            completed = subprocess.run([executable], capture_output=True, timeout=15)
            self.assertEqual(completed.returncode, 0, (completed.stdout + completed.stderr).decode(errors="replace"))
            self.assertIn(b"8 passed", completed.stdout)

    @unittest.skipUnless(os.name == "nt", "uses native Win64 CRT imports")
    def test_title_crt_and_hle_guest_matches_native(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        compiler = aot.prepare_recompiler(upstream, Path(os.environ["CARGO_TARGET_DIR"]).resolve())
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)

            def import_lib(module, symbols):
                definition = output / (module + ".def")
                library = output / (module + ".lib")
                definition.write_text(f"LIBRARY {module}\nEXPORTS\n" + "\n".join(symbols) + "\n", encoding="ascii")
                ios.run_tool([linker, "/lib", "/machine:x64", f"/def:{definition}", f"/out:{library}"])
                return library

            def compile_coff(source, obj, includes=()):
                ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-O2", "-ffreestanding",
                              "-fno-stack-protector", *includes, "-c", source, "-o", obj])

            heap = import_lib("api-ms-win-crt-heap-l1-1-0.dll", ("malloc", "calloc", "free"))
            string = import_lib("api-ms-win-crt-string-l1-1-0.dll", ("strncmp", "strcpy_s"))
            runtime = import_lib("api-ms-win-crt-runtime-l1-1-0.dll", ("_initialize_onexit_table",))
            interlocked = import_lib("api-ms-win-core-interlocked-l1-1-0.dll", (
                "InitializeSListHead", "InterlockedPushEntrySList", "InterlockedFlushSList",
            ))
            threads = import_lib("api-ms-win-core-processthreads-l1-1-0.dll",
                                 ("GetCurrentThreadId", "GetCurrentProcess"))
            errors = import_lib("api-ms-win-core-errorhandling-l1-1-0.dll", ("GetLastError", "SetLastError"))
            rtl = import_lib("api-ms-win-core-rtlsupport-l1-1-0.dll", ("RtlPcToFileHeader", "RtlCaptureContext"))
            util = import_lib("api-ms-win-core-util-l1-1-0.dll", ("EncodePointer", "DecodePointer"))
            process_exit = import_lib("kernel32.dll", ("ExitProcess",))
            native, guest_obj = output / "guest.dll", output / "guest.obj"
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                          ios.FIXTURES / "title_crt_guest.s", "-o", guest_obj])
            ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/export:title_crt_guest",
                          f"/out:{native}", guest_obj, heap, string, runtime, threads, errors, rtl, interlocked, util])
            metadata = inspect_module(native, native.name)
            self.assertEqual(len(metadata["imports"]), 17)
            self.assertTrue(all(title_inspection.binding_for(row) for row in metadata["imports"]))
            defines = {"TITLE_CRT_IMAGE_BYTES": metadata["imageSize"],
                       "TITLE_CRT_ENTRY": metadata["exports"][0]["rva"]}
            defines.update({f"TITLE_{row['function'].upper()}_IAT": row["iatRVA"] for row in metadata["imports"]})
            (output / "title_crt_image.h").write_text(
                "".join(f"#define {key} {value}u\n" for key, value in defines.items()), encoding="ascii")
            lifted = output / "lifted"
            lifted.mkdir()
            process = subprocess.run([compiler, "lift-split", native, lifted, "64"],
                                     capture_output=True, text=True, check=True)
            self.assertIn("1 functions, 1 lifted, 0 stubbed", process.stdout + process.stderr)
            includes = ("-I", output, "-I", lifted, "-isystem", upstream / "tools/ios/sysroot/usr/include")
            objs = []
            for source in [*sorted(lifted.glob("tu_*.c")), lifted / "table.c", lifted / "rt_unit.c",
                           ios.FIXTURES / "title_crt_test_bridge.c"]:
                obj = output / (source.stem + ".obj")
                compile_coff(source, obj, includes)
                objs.append(obj)
            translated = output / "lifted.dll"
            ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", f"/out:{translated}", *objs, heap,
                          process_exit])
            # Run the lifted code in a subprocess so a bad dispatch fails the test without terminating the suite.
            command = (
                "import ctypes, sys\n"
                "dll = ctypes.WinDLL(sys.argv[1])\n"
                "native = dll.title_crt_guest\n"
                "native.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]\n"
                "translated = ctypes.WinDLL(sys.argv[2])\n"
                "lifted = translated.title_crt_lifted\n"
                "for _ in range(2):\n"
                "    native_result = native(dll._handle, 1, None)\n"
                "    results = native_result, lifted()\n"
                "    assert results == (17, 17), results\n"
                "    assert native(dll._handle, 0, None) == 1\n"
                "    assert native(dll._handle, 1, 1) == 0\n"
                "    lifecycle = translated.title_attach_sequence_test()\n"
                "    assert lifecycle == 0, lifecycle\n"
            )
            completed = subprocess.run([sys.executable, "-c", command, native, translated],
                                       capture_output=True, timeout=15)
            self.assertEqual(completed.returncode, 0, completed.stderr.decode(errors="replace"))
            boundary_command = (
                "import ctypes, sys\n"
                "test = ctypes.WinDLL(sys.argv[1]).title_execution_boundary_test\n"
                "print('Entering synthetic guest', flush=True)\n"
                "test(int(sys.argv[2]))\n"
            )
            with self.assertRaises(subprocess.TimeoutExpired) as deadline:
                subprocess.run([sys.executable, "-c", boundary_command, translated, "1"],
                               capture_output=True, timeout=3)
            self.assertIn(b"Entering synthetic guest", deadline.exception.stdout or b"")
            invalid = subprocess.run([sys.executable, "-c", boundary_command, translated, "2"],
                                     capture_output=True, timeout=15)
            self.assertIn(b"Entering synthetic guest", invalid.stdout)
            self.assertEqual(invalid.returncode, 93)

    @unittest.skipUnless(os.name == "nt", "uses a native Windows test library")
    def test_title_dispatch_table_with_extra_entries(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            obj, library = output / "dispatch.obj", output / "dispatch.dll"
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-O2", "-ffreestanding",
                          "-fno-stack-protector", "-I", upstream / "crates/baremetal-recomp/src",
                          "-isystem", upstream / "tools/ios/sysroot/usr/include",
                          "-c", ios.FIXTURES / "title_dispatch_validation_test.c", "-o", obj])
            ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", f"/out:{library}", obj])
            compiled = ctypes.WinDLL(str(library))
            try:
                test = compiled.title_dispatch_validation_test
                test.argtypes, test.restype = [], ctypes.c_uint32
                self.assertEqual(test(), 0)
            finally:
                import _ctypes
                _ctypes.FreeLibrary(compiled._handle)

    @unittest.skipUnless(os.name == "nt", "uses native Win32 reference APIs")
    def test_title_system_import_callbacks_against_native_values(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            obj, library = output / "handlers.obj", output / "handlers.dll"
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-O2", "-ffreestanding",
                          "-fno-stack-protector", "-I", upstream / "crates/baremetal-recomp/src",
                          "-I", aot.ROOT / "SSDProbe/Sources",
                          "-isystem", upstream / "tools/ios/sysroot/usr/include",
                          "-c", ios.FIXTURES / "title_system_imports_test.c", "-o", obj])
            ios.run_tool([linker, "/dll", f"/out:{library}", obj,
                          "kernel32.lib", "msvcrt.lib", "vcruntime.lib", "ucrt.lib"])
            # Ask the Windows loader for the exact API-set names. This is a desktop
            # reference for the providers, independent of title files.
            filetime = ctypes.c_uint64()
            utc = ctypes.WinDLL("api-ms-win-core-sysinfo-l1-1-0.dll", winmode=0x800).GetSystemTimeAsFileTime
            utc.argtypes, utc.restype = [ctypes.POINTER(ctypes.c_uint64)], None
            utc(ctypes.byref(filetime))
            process = ctypes.WinDLL("api-ms-win-core-processthreads-l1-1-0.dll", winmode=0x800).GetCurrentProcessId
            process.argtypes, process.restype = [], ctypes.c_uint32
            counter = ctypes.WinDLL("api-ms-win-core-profile-l1-1-0.dll", winmode=0x800).QueryPerformanceCounter
            counter.argtypes, counter.restype = [ctypes.POINTER(ctypes.c_int64)], ctypes.c_int32
            first, second = ctypes.c_int64(), ctypes.c_int64()
            self.assertTrue(counter(ctypes.byref(first)) and counter(ctypes.byref(second)))
            self.assertGreaterEqual(second.value, first.value)
            compiled = ctypes.WinDLL(str(library))
            test = compiled.title_system_imports_test
            test.argtypes, test.restype = [ctypes.c_uint64, ctypes.c_uint32], ctypes.c_uint32
            try:
                self.assertEqual(test(filetime.value, process()), 0)
                self.assertEqual(compiled.title_narrow_environment_test(), 0)
                self.assertEqual(compiled.title_narrow_arguments_test(), 0)
                self.assertEqual(compiled.title_thread_notices_test(), 0)
                self.assertEqual(compiled.title_crt_exit_test(), 0)
                self.assertEqual(compiled.title_pointer_cookie_test(), 0)
                self.assertEqual(compiled.title_exception_filter_test(), 0)
                self.assertEqual(compiled.title_expanded_crt_test(), 0)
                kernel = ctypes.WinDLL("kernel32", winmode=0x800)
                native_pid = kernel.GetProcessId
                native_pid.argtypes, native_pid.restype = [ctypes.c_void_p], ctypes.c_uint32
                native_startup = kernel.GetStartupInfoW
                native_startup.argtypes, native_startup.restype = [ctypes.c_void_p], None
                startup = (ctypes.c_uint64 * 32)()
                native_startup(startup)
                process_test = compiled.title_process_state_test
                self.assertEqual(compiled.title_startup_storage_test(), 0)
                self.assertEqual(compiled.title_crt_stream_test(), 0)
                self.assertEqual(compiled.title_new_handler_test(), 0)
                self.assertEqual(compiled.title_invalid_parameter_test(), 0)
                self.assertEqual(compiled.title_diagnostic_test(), 0)
                self.assertEqual(compiled.title_tokenize_test(), 0)
                self.assertEqual(compiled.title_secure_string_test(), 0)
                self.assertEqual(compiled.title_onexit_registration_test(), 0)
                self.assertEqual(compiled.title_crt_writable_test(), 0)
                self.assertEqual(compiled.title_standard_stream_test(), 0)
                self.assertEqual(compiled.title_xmem_heap_test(), 0)
                self.assertEqual(compiled.title_xmem_query_test(), 0)
                self.check_root_signature_against_d3d12(compiled)
                process_test.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
                process_test.restype = ctypes.c_uint32
                self.assertEqual(process_test(native_pid(ctypes.c_void_p(-1)), startup[0] & 0xFFFFFFFF), 0)
                ucrt = ctypes.CDLL("ucrtbase.dll", winmode=0x800)
                ctype_table = ucrt.__getattr__("__pctype_func")
                ctype_table.argtypes, ctype_table.restype = [], ctypes.POINTER(ctypes.c_uint16)
                locale_values = [ucrt.__getattr__(name) for name in
                                 ("___mb_cur_max_func", "___lc_codepage_func", "___lc_collate_cp_func")]
                ucrt.setlocale.argtypes, ucrt.setlocale.restype = [ctypes.c_int, ctypes.c_char_p], ctypes.c_char_p
                original_locale = ucrt.setlocale(0, None)
                locale_test = compiled.title_locale_test
                locale_test.argtypes = [ctypes.POINTER(ctypes.c_uint16)] + [ctypes.c_uint32] * 3
                locale_test.restype = ctypes.c_uint32
                try:
                    self.assertEqual(ucrt.setlocale(0, b"C"), b"C")
                    self.assertEqual(locale_test(ctype_table(), *(function() for function in locale_values)), 0)
                finally:
                    ucrt.setlocale(0, original_locale)
                ucrt._wfopen.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
                ucrt._wfopen.restype = ctypes.c_void_p
                ucrt._fseeki64.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_int]
                ucrt._ftelli64.argtypes, ucrt._ftelli64.restype = [ctypes.c_void_p], ctypes.c_int64
                ucrt.fclose.argtypes = [ctypes.c_void_p]
                native_file = output / "binary-stream-reference"
                native_file.write_bytes(b"AB")
                stream = ucrt._wfopen(str(native_file), "rb")
                self.assertTrue(stream)
                try:
                    self.assertEqual(ucrt._fseeki64(stream, (1 << 32) + 32, 0), 0)
                    self.assertEqual(ucrt._fseeki64(stream, -2, 1), 0)
                    self.assertEqual(ucrt._ftelli64(stream), (1 << 32) + 30)
                finally:
                    self.assertEqual(ucrt.fclose(stream), 0)
                character_test = compiled.title_character_test
                character_test.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
                character_test.restype = ctypes.c_uint32
                for mode, name in enumerate(("isupper", "islower", "isdigit", "isspace", "isxdigit",
                                             "isalpha", "isalnum", "tolower", "toupper")):
                    native = getattr(ucrt, name)
                    native.argtypes = [ctypes.c_int]
                    native.restype = ctypes.c_int
                    for character in range(128):
                        self.assertEqual(character_test(mode, character), native(character), (name, character))
                ucrt.atol.argtypes, ucrt.atol.restype = [ctypes.c_char_p], ctypes.c_long
                ucrt._errno.restype = ctypes.POINTER(ctypes.c_int)
                convert = compiled.title_atol_test
                convert.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32]
                convert.restype = ctypes.c_uint64
                native_errno = ucrt._errno()
                saved_errno = native_errno[0]
                try:
                    for value in (b"", b" \t-42x", b"+19", b"no digits", b"-2147483648",
                                  b"2147483647", b"2147483648", b"-2147483649", b"999999999999999999999"):
                        native_errno[0] = 7
                        expected = ucrt.atol(value) & 0xFFFFFFFF
                        expected_errno = native_errno[0]
                        self.assertEqual(convert(value, len(value) + 1, 7), (expected_errno << 32) | expected)
                    self.assertEqual(convert(b"12", 2, 0), 22 << 32)
                    self.assertEqual(convert(None, 0, 0), 22 << 32)
                finally:
                    native_errno[0] = saved_errno
                self.check_integer_conversions(compiled, ucrt)
                self.check_c_locale_conversions(compiled, ucrt)
                self.check_crt_math(compiled, ucrt)
                from concurrent.futures import ThreadPoolExecutor
                from threading import Barrier
                self.assertEqual(compiled.title_critical_test_init(), 1)
                worker = compiled.title_critical_test_worker
                worker.argtypes, worker.restype = [ctypes.c_uint32], None
                isolation = compiled.title_crt_thread_isolation_test
                isolation.argtypes, isolation.restype = [ctypes.c_uint32], ctypes.c_uint32
                barrier = Barrier(2)

                def run_guest_context(index):
                    barrier.wait()
                    worker(index)
                    barrier.wait()
                    return isolation(index)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    self.assertEqual(list(pool.map(run_guest_context, range(2))), [0, 0])
                self.assertEqual(compiled.title_critical_test_finish(), 16384)
                sync_test = compiled.title_sync_test
                sync_test.argtypes, sync_test.restype = [ctypes.c_uint32, ctypes.c_int], ctypes.c_uint32
                for critical in (0, 1):
                    self.assertEqual(sync_test(0, critical), 0)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        calls = [pool.submit(sync_test, role, critical) for role in (1, 2)]
                        self.assertEqual([call.result() for call in calls], [0, 0])
                    self.assertEqual(sync_test(3, critical), 0)
                events = compiled.title_event_test
                events.argtypes, events.restype = [ctypes.c_uint32], ctypes.c_uint32
                self.assertEqual(events(0), 0)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    calls = [pool.submit(events, role) for role in (1, 2)]
                    self.assertEqual([call.result() for call in calls], [0, 0])
                self.assertEqual(events(3), 0)
            finally:
                # Windows holds the DLL file open until the module is released.
                import _ctypes
                _ctypes.FreeLibrary(compiled._handle)

    def check_integer_conversions(self, compiled, ucrt):
        trial = compiled.title_integer_conversion_test
        trial.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                          ctypes.c_uint64, ctypes.c_uint32, ctypes.c_int]
        trial.restype = ctypes.c_uint32
        native_errno = ucrt._errno()
        saved = native_errno[0]
        names = ("strtol", "strtoul", "strtoll", "strtoull", "wcstoull", "atoi", "atoll", "_wtoi")
        try:
            for kind, name in enumerate(names):
                native = getattr(ucrt, name)
                decimal = kind >= 5
                bits = 64 if kind in (2, 3, 4, 6) else 32
                native.argtypes = [ctypes.c_void_p]
                if not decimal:
                    native.argtypes += [ctypes.POINTER(ctypes.c_void_p), ctypes.c_int]
                native.restype = ctypes.c_uint64 if bits == 64 else ctypes.c_uint32
                for value, base in (("  -42z", 10), ("", 10), ("  +Q", 10), ("-0x1af!", 0),
                                    ("0x?", 16), ("0748", 0), ("Zz", 36), ("2147483648", 10),
                                    ("-9223372036854775808", 10), ("18446744073709551616!", 10)):
                    if decimal and base != 10:
                        continue
                    data = (ctypes.create_unicode_buffer(value) if kind in (4, 7)
                            else ctypes.create_string_buffer(value.encode("ascii")))
                    end = ctypes.c_void_p()
                    native_errno[0] = 0
                    expected = native(data) if decimal else native(data, ctypes.byref(end), base)
                    error = native_errno[0]
                    offset = 0 if decimal else end.value - ctypes.addressof(data)
                    self.assertEqual(trial(data, ctypes.sizeof(data), kind, base, expected, offset, error),
                                     0, (name, value, base))
        finally:
            native_errno[0] = saved

    def check_c_locale_conversions(self, compiled, ucrt):
        trial = compiled.title_c_locale_test
        trial.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p,
                          ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_int)]
        trial.restype = ctypes.c_uint64
        ucrt.setlocale.argtypes, ucrt.setlocale.restype = [ctypes.c_int, ctypes.c_char_p], ctypes.c_char_p
        original_locale, native_errno = ucrt.setlocale(0, None), ucrt._errno()
        saved = native_errno[0]
        self.assertEqual(ucrt.setlocale(0, b"C"), b"C")
        try:
            for mode, name, inputs in (
                (0, "wcstombs", ["ABC", "", "a\u00ffz", "a\u0100z", "a\ud800z"]),
                (1, "mbstowcs", [b"ABC", b"", b"a\xffz"]),
            ):
                native = getattr(ucrt, name)
                native.argtypes, native.restype = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t], ctypes.c_size_t
                for value in inputs:
                    data = ctypes.create_unicode_buffer(value) if mode == 0 else ctypes.create_string_buffer(value)
                    for count in (0, 1, 3, 5):
                        for query in (False, True):
                            out = ctypes.create_string_buffer(b"@" * 16)
                            expected = ctypes.create_string_buffer(b"@" * 16)
                            native_errno[0] = 0
                            result = native(None if query else expected, data, count)
                            error = ctypes.c_int()
                            observed = trial(mode, data, ctypes.sizeof(data), None if query else out,
                                             16, count, ctypes.byref(error))
                            self.assertEqual((observed, error.value, out.raw), (result, native_errno[0], expected.raw),
                                             (name, value, count, query))
            for mode, name, width in ((2, "btowc", 16), (3, "wctob", 32)):
                native = getattr(ucrt, name)
                native.argtypes = [ctypes.c_int if mode == 2 else ctypes.c_uint16]
                native.restype = ctypes.c_uint16 if mode == 2 else ctypes.c_uint32
                for value in (-1, 0, 0x7f, 0x80, 0xff, 0x100, 0xffff):
                    error = ctypes.c_int()
                    result = trial(mode, None, 0, None, 0, value & 0xFFFFFFFF, ctypes.byref(error))
                    self.assertEqual(result, native(value), (name, width, value))
            ucrt.strerror.argtypes, ucrt.strerror.restype = [ctypes.c_int], ctypes.c_char_p
            for value in range(-1, 142):
                out, error = ctypes.create_string_buffer(64), ctypes.c_int()
                self.assertEqual(trial(4, None, 0, out, 64, value & 0xFFFFFFFF, ctypes.byref(error)), 1)
                self.assertEqual(out.value, ucrt.strerror(value), value)
        finally:
            ucrt.setlocale(0, original_locale)
            native_errno[0] = saved

    def check_crt_math(self, compiled, ucrt):
        trial = compiled.title_math_test
        trial.argtypes = [ctypes.c_uint, ctypes.c_uint64, ctypes.c_uint64,
                          ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        trial.restype = ctypes.c_uint64
        native_errno = ucrt._errno()
        saved = native_errno[0]
        try:
            for mode, (name, vectors) in enumerate((
                ("ceilf", [(-0.2, 0), (1.25, 0)]),
                ("log", [(1.0, 0), (0.0, 0), (-1.0, 0), (float("nan"), 0)]),
                ("logf", [(1.0, 0), (0.0, 0), (-1.0, 0)]),
                ("pow", [(3.0, 2.0), (-2.0, 0.5), (1e200, 2), (1e-200, 2)]),
                ("powf", [(3.0, 2), (0.0, -2), (1e20, 2), (1e-30, 2)]),
                ("ldexp", [(1.5, 2), (1.0, 1024), (1.0, -1100)]),
                ("frexp", [(1.5, 0), (-1e-310, 0), (float("inf"), 0), (float("nan"), 0)]),
            )):
                dtype, code = ((ctypes.c_float, "f") if name.endswith("f") else (ctypes.c_double, "d"))
                native = getattr(ucrt, name)
                native.restype = dtype
                native.argtypes = [dtype]
                if mode in (3, 4):
                    native.argtypes += [dtype]
                elif mode == 5:
                    native.argtypes += [ctypes.c_int]
                elif mode == 6:
                    native.argtypes += [ctypes.POINTER(ctypes.c_int)]
                for a, b in vectors:
                    expected_exp, observed_exp, observed_errno = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
                    native_errno[0] = 0
                    second = b & 0xFFFFFFFF if mode == 5 else int.from_bytes(struct.pack("<" + code, b), "little")
                    if mode == 6:
                        expected = native(a, ctypes.byref(expected_exp))
                    elif len(native.argtypes) == 2:
                        expected = native(a, b)
                    else:
                        expected = native(a)
                    expected_errno = native_errno[0]
                    raw = trial(mode, int.from_bytes(struct.pack("<" + code, a), "little"), second,
                                ctypes.byref(observed_exp), ctypes.byref(observed_errno))
                    observed = struct.unpack_from("<" + code, raw.to_bytes(8, "little"))[0]
                    if math.isnan(expected):
                        self.assertTrue(math.isnan(observed), name)
                    else:
                        self.assertEqual(observed, expected, (name, a, b))
                        self.assertEqual(math.copysign(1, observed), math.copysign(1, expected), name)
                    self.assertEqual((observed_errno.value, observed_exp.value),
                                     (expected_errno, expected_exp.value), (name, a, b))
        finally:
            native_errno[0] = saved

    def check_root_signature_against_d3d12(self, compiled):
        d3d12 = ctypes.WinDLL("d3d12.dll", winmode=0x800)
        serialize = d3d12.D3D12SerializeVersionedRootSignature
        out_type = ctypes.POINTER(ctypes.c_void_p)
        serialize.argtypes = [ctypes.c_void_p, out_type, out_type]
        serialize.restype = ctypes.c_int32
        checked = compiled.title_root_signature_test
        checked.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        checked.restype = ctypes.c_uint32
        for version in (1, 2):
            desc, parameter = ctypes.create_string_buffer(48), ctypes.create_string_buffer(32)
            struct.pack_into("<I", desc, 0, version)
            struct.pack_into("<I", desc, 8, 1)
            struct.pack_into("<Q", desc, 16, ctypes.addressof(parameter))
            struct.pack_into("<I", parameter, 0, 1)
            struct.pack_into("<III", parameter, 8, 2, 3, 4)
            buffer, errors = ctypes.c_void_p(), ctypes.c_void_p()
            status = serialize(desc, ctypes.byref(buffer), ctypes.byref(errors))
            try:
                self.assertEqual(status, 0)
                self.assertTrue(buffer.value)
                table = ctypes.cast(buffer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
                pointer = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(table[3])
                size = ctypes.WINFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(table[4])
                container = ctypes.string_at(pointer(buffer), size(buffer))
                self.assertEqual(container[:4], b"DXBC")
                count, = struct.unpack_from("<I", container, 28)
                offsets = struct.unpack_from(f"<{count}I", container, 32)
                root, = (offset for offset in offsets if container[offset:offset + 4] == b"RTS0")
                length, = struct.unpack_from("<I", container, root + 4)
                native_payload = container[root + 8:root + 8 + length]
                output = ctypes.create_string_buffer(48)
                self.assertEqual(checked(output, len(output), version), 0)
                self.assertEqual(output.raw, native_payload)
            finally:
                for blob in (buffer, errors):
                    if blob.value:
                        table = ctypes.cast(blob, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
                        ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(table[2])(blob)

    def test_prepares_typed_and_unresolved_imports_in_same_synthetic_pe(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        target = Path(os.environ["CARGO_TARGET_DIR"]).resolve()
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        compiler = aot.prepare_recompiler(upstream, target)
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        root = aot.ROOT / "build/title-inspection"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            parent = Path(directory)
            guest = parent / "guest.exe"
            obj = parent / "guest.obj"
            libraries = []
            for name, symbols in (
                ("VCRUNTIME140.dll", ("memcpy", "synthetic_unknown")),
                ("api-ms-win-core-profile-l1-1-0.dll", ("QueryPerformanceCounter",)),
                ("api-ms-win-core-sysinfo-l1-1-0.dll", ("GetSystemTimeAsFileTime",)),
                ("api-ms-win-core-processthreads-l1-1-0.dll", ("GetCurrentProcessId",)),
            ):
                definition = parent / f"{name}.def"
                library = parent / f"{name}.lib"
                definition.write_text(f"LIBRARY {name}\nEXPORTS\n " + "\n ".join(symbols) + "\n", encoding="ascii")
                ios.run_tool([linker, "/lib", "/machine:x64", f"/def:{definition}", f"/out:{library}"])
                libraries.append(library)
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                          ios.FIXTURES / "title_binding_guest.s", "-o", obj])
            ios.run_tool([linker, "/nodefaultlib", "/timestamp:0", "/entry:binding_run",
                          "/subsystem:console", "/export:binding_run", f"/out:{guest}", obj, *libraries])
            module = inspect_module(guest, guest.name)
            resolver = ImportResolver([module])
            bindings = [dict(row, resolution=resolver.resolve(row["module"], row["function"]))
                        for row in module["imports"]]
            prior = parent / "prior"
            prior.mkdir()
            experiment = Experiment(prior, 60)
            digest = aot.digest(guest)
            experiment.report.update(inputSHA256=digest, compilerSHA256=aot.digest(compiler),
                                     selected=dict(tls=module["tls"], exceptionBytes=module["exceptionDirectoryBytes"],
                                                   relocations=module["relocations"], importSlots=5), imports=bindings)
            self.assertTrue(run(experiment, guest, dict(path=guest.name, sha256=digest), compiler, upstream, llvm, None),
                            experiment.report)
            output = parent / "prepared"
            title_inspection.prepare(guest, prior, output, upstream, llvm)
            report = json.loads((output / "private-inspection.json").read_text())
            self.assertEqual(report["schemaVersion"], 2)
            counts = report["importCounts"]
            self.assertEqual((counts["discovered"], counts["classified"], counts["supported"], counts["unresolved"]),
                             (5, 5, 4, 1))
            self.assertIsNone(counts["bound"])
            rows = {row["function"]: row for row in report["imports"]}
            self.assertEqual(rows["memcpy"]["provider"], "MetalCity title_copy_import")
            self.assertEqual(rows["QueryPerformanceCounter"]["provider"], "MetalCity title_counter_import")
            self.assertEqual(rows["GetSystemTimeAsFileTime"]["provider"], "MetalCity title_filetime_import")
            self.assertEqual(rows["GetCurrentProcessId"]["provider"], "MetalCity title_process_id_import")
            self.assertIsNotNone(rows["synthetic_unknown"]["remainingBlocker"])
            generic = parent / "generic.ipa"
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }))
                info = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o755) << 16
                archive.writestr(info, sample_macho(library=False) + title_inspection.EXPORTS[0][1:] + b"\0"
                                 + title_inspection.WORKER_APP_MARKER + b"\0")
            generic_hash = aot.digest(generic)
            ipa = parent / "synthetic-binding.ipa"
            packaged = title_inspection.package(generic, output, ipa)
            self.assertEqual(generic_hash, aot.digest(generic))
            self.assertTrue(packaged["signingRequired"])
            with zipfile.ZipFile(ipa) as archive:
                embedded = packaged["embedded"]
                self.assertEqual(archive.read(embedded), (output / "analysis.dylib").read_bytes())
                provenance = json.loads(archive.read(embedded.rsplit("/", 1)[0] + "/AOTManifest.json"))
                self.assertEqual(provenance["identity"], report["identity"])
                self.assertNotIn("private-inspection.json", archive.namelist())

    def test_controlled_inspection_rebuilds_synthetic_pe_and_rejects_bad_metadata(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        target = Path(os.environ["CARGO_TARGET_DIR"]).resolve()
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        compiler = aot.prepare_recompiler(upstream, target)
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        root = aot.ROOT / "build/title-inspection"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            parent = Path(directory)
            game, engine, _ = multi.generate(clang, linker, parent)
            module = inspect_module(game, game.name)
            resolver = ImportResolver([module, inspect_module(engine, engine.name)])
            bindings = [dict(row, resolution=resolver.resolve(row["module"], row["function"]))
                        for row in module["imports"]]
            self.assertEqual(bindings[0]["resolution"]["status"], "local export candidate")
            data = game.read_bytes()
            preferred, image, _, fixups, slots = title_inspection.image_plan(data, module, bindings)
            self.assertEqual((len(fixups), len(slots)), (1, 1))
            slot, target_rva = fixups[0]
            self.assertEqual(struct.unpack_from("<Q", image, slot)[0], preferred + target_rva)
            with self.assertRaisesRegex(ValueError, "import report disagrees"):
                title_inspection.image_plan(data, module, [])
            original_import = module["imports"][0]
            for invalid in (
                [original_import, original_import],
                [dict(original_import, iatRVA=original_import["iatRVA"] + 1)],
                [dict(original_import, iatRVA=module["imageSize"])],
            ):
                with self.subTest(imports=invalid), self.assertRaisesRegex(ValueError, "Invalid or duplicate IAT"):
                    title_inspection.image_plan(data, dict(module, imports=invalid), invalid)
            pe = PE(BytesIO(data), len(data))
            corrupt = bytearray(data)
            struct.pack_into("<Q", corrupt, pe.offset(slot, 8), (1 << 64) - 1)
            with self.assertRaisesRegex(ValueError, "DIR64 target"):
                title_inspection.image_plan(corrupt, module, bindings)

            prior = parent / "prior"
            prior.mkdir()
            experiment = Experiment(prior, 60)
            digest = aot.digest(game)
            experiment.report.update(inputSHA256=digest, compilerSHA256=aot.digest(compiler),
                                     selected=dict(tls=module["tls"], exceptionBytes=module["exceptionDirectoryBytes"],
                                                   relocations=module["relocations"], importSlots=1), imports=bindings)
            self.assertTrue(run(experiment, game, dict(path=game.name, sha256=digest), compiler, upstream, llvm, None),
                            experiment.report)
            output = parent / "prepared"
            title_inspection.prepare(game, prior, output, upstream, llvm)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertFalse(manifest["initializationEnabled"])
            self.assertEqual((manifest["abiVersion"], manifest["importsSupported"]), (2, 0))
            self.assertEqual((manifest["relocationCount"], manifest["importCount"], manifest["importsBound"]), (1, 1, 0))
            self.assertEqual(manifest["librarySHA256"], aot.digest(output / "analysis.dylib"))
            self.assertFalse((output / "intermediates").exists())
            with self.assertRaisesRegex(ValueError, "PE changed"):
                title_inspection.prepare(engine, prior, parent / "mismatched", upstream, llvm)

            engine_prior = parent / "engine-prior"
            engine_prior.mkdir()
            engine_module = inspect_module(engine, engine.name)
            engine_digest = aot.digest(engine)
            engine_experiment = Experiment(engine_prior, 60)
            engine_experiment.report.update(
                inputSHA256=engine_digest, compilerSHA256=aot.digest(compiler),
                selected=dict(path=engine.name, relocations=engine_module["relocations"], importSlots=0),
                imports=[],
            )
            self.assertTrue(run(engine_experiment, engine, dict(path=engine.name, sha256=engine_digest),
                                compiler, upstream, llvm, None), engine_experiment.report)
            joint = parent / "paired"
            title_inspection.prepare(game, prior, joint, upstream, llvm, (engine, engine_prior))
            paired = json.loads((joint / "manifest.json").read_text())
            lift = json.loads((joint / "report.json").read_text())["stages"]["lift"]
            self.assertEqual((lift["status"], lift["dependencyFunctionCount"]), ("passed", 1))
            self.assertEqual(paired["importsSupported"], 1)
            self.assertEqual(paired["dependency"]["functionCount"], 1)
            self.assertEqual(paired["dependency"]["peSHA256"], engine_digest)
            self.assertEqual((paired["pairDetailsVersion"], paired["crossBindings"],
                              paired["dependency"]["crossBindings"]), (2, 1, 0))
            audit = json.loads((joint / "private-inspection.json").read_text())
            self.assertEqual(paired["initializationPlan"]["order"], ["dependency", "primary"])
            self.assertNotIn("entryRVA", paired["initializationPlan"]["modules"]["primary"])
            self.assertIn("entryRVA", audit["initializationPlan"]["modules"]["primary"])
            self.assertEqual(audit["imports"][0]["bindingStatus"], "lifted dependency export")
            self.assertEqual(audit["imports"][0]["providerRVA"], engine_module["exports"][0]["rva"])
            ios.inspect_macho(
                (joint / "analysis.dylib").read_bytes(),
                required_exports=title_inspection.EXPORTS + (title_inspection.MULTI_EXPORT,
                                                              title_inspection.PAIR_DETAILS_EXPORT),
                expected_install_name=title_inspection.INSTALL_NAME, forbid_initializers=True,
            )
            for mode in ("original", "detailed", "runtime", "initialization", "memory"):
                generic = parent / f"generic-{mode}.ipa"
                with zipfile.ZipFile(generic, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    app = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                    app.create_system = 3
                    app.external_attr = (stat.S_IFREG | 0o755) << 16
                    marker = title_inspection.PAIR_DETAILS_EXPORT if mode != "original" else title_inspection.EXPORTS[0]
                    app_bytes = (sample_macho(library=False) + marker[1:] + b"\0"
                                 + title_inspection.WORKER_APP_MARKER + b"\0")
                    if mode in ("runtime", "initialization", "memory"):
                        app_bytes += title_inspection.RUNTIME_REPORT_MARKER + b"\0"
                    if mode in ("initialization", "memory"):
                        app_bytes += title_inspection.INITIALIZATION_REPORT_MARKER + b"\0"
                    if mode == "memory":
                        app_bytes += title_inspection.INITIALIZATION_MEMORY_MARKER + b"\0"
                    archive.writestr(app, app_bytes)
                digest = aot.digest(generic)
                ipa = parent / f"synthetic-pair-{mode}.ipa"
                if mode != "original":
                    result = title_inspection.package(
                        generic, joint, ipa, require_pair_diagnostics=True, require_runtime_report=mode == "runtime",
                        require_initialization_report=mode == "initialization",
                        require_memory_report=mode == "memory",
                    )
                    with zipfile.ZipFile(ipa) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertEqual(archive.read(result["embedded"]), (joint / "analysis.dylib").read_bytes())
                else:
                    with self.assertRaisesRegex(ValueError, "ABI|entry point|diagnostic"):
                        title_inspection.package(generic, joint, ipa, require_pair_diagnostics=True)
                if mode in ("original", "detailed"):
                    rejected = parent / f"rejected-runtime-{mode}.ipa"
                    with self.assertRaisesRegex(ValueError, "predates the requested diagnostic"):
                        title_inspection.package(generic, joint, rejected, require_runtime_report=True)
                    self.assertFalse(rejected.exists())
                if mode == "runtime":
                    rejected = parent / "rejected-initialization.ipa"
                    with self.assertRaisesRegex(ValueError, "predates the requested diagnostic"):
                        title_inspection.package(generic, joint, rejected, require_initialization_report=True)
                    self.assertFalse(rejected.exists())
                if mode == "initialization":
                    rejected = parent / "rejected-memory.ipa"
                    with self.assertRaisesRegex(ValueError, "predates the requested diagnostic"):
                        title_inspection.package(generic, joint, rejected, require_memory_report=True)
                    self.assertFalse(rejected.exists())
                self.assertEqual(aot.digest(generic), digest)

    def test_lifts_synthetic_fixture_and_rejects_unsupported_instruction(self):
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"])
        target = Path(os.environ["CARGO_TARGET_DIR"])
        llvm = Path(os.environ["METALCITY_LLVM_BIN"])
        compiler = aot.prepare_recompiler(upstream, target)
        clang = ios.find_tool("clang", llvm)
        linker = ios.find_tool("lld-link", llvm)
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            for unsupported in (False, True):
                with self.subTest(unsupported=unsupported):
                    output = parent / str(unsupported)
                    output.mkdir()
                    image = output / "fixture.dll"
                    aot.generate_pe(clang, linker, image, unsupported=unsupported)
                    inventory = dict(inspect_module(image, image.name), sha256=aot.digest(image))
                    experiment = Experiment(output, 60)
                    success = run(experiment, image, inventory, compiler, upstream, llvm, None)
                    self.assertFalse((output / "intermediates").exists())
                    self.assertFalse(experiment.report["runtimeVerified"])
                    if unsupported:
                        self.assertFalse(success, experiment.report)
                        self.assertIn("rdmsr", (output / "unsupported.log").read_text().lower())
                        self.assertFalse((output / "analysis.dylib").exists())
                        self.assertEqual(experiment.report["stages"]["compile"]["status"], "not-run")
                    else:
                        evidence = "\n".join(path.read_text(encoding="utf-8", errors="replace")
                                             for path in output.glob("*.log")) if not success else ""
                        self.assertTrue(success, f"{experiment.report}\n{evidence}")
                        self.assertEqual(experiment.report["stages"]["lift"]["functionCount"], 2)
                        self.assertEqual(experiment.report["stages"]["inspect"]["platform"], "iOS device")
