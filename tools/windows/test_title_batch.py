import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

import aot_fixture as aot
import ios_toolchain as ios
import title_batch as batch
from title_startup_audit import audit

from test_ios_toolchain import sample_macho
from analyze_title import inspect_module


class BatchTests(unittest.TestCase):
    def test_dependency_groups_hold_cycles_together_and_precede_dependents(self):
        edges = {"entry.exe": ["a.dll", "solo.dll"], "a.dll": ["b.dll"], "b.dll": ["a.dll", "c.dll"],
                 "c.dll": [], "solo.dll": [], "unreachable.dll": []}
        self.assertEqual(batch.dependency_groups("entry.exe", edges),
                         [["c.dll"], ["a.dll", "b.dll"], ["solo.dll"], ["entry.exe"]])

    def test_graph_keeps_slots_and_unique_pairs_separate(self):
        executable = {"path": "game.exe", "architecture": "x86-64", "entryRVA": "0x1000",
                      "imageSize": 8192, "tls": False, "delayImportsPresent": False,
                      "exceptionDirectoryBytes": 12, "exports": []}
        slot = {"module": "engine.dll", "function": "#1"}
        dll = dict(executable, path="lib/engine.dll", imageSize=4096,
                   imports=[], tls=True, exports=[{"name": None, "ordinal": 1,
                                                  "rva": "0x1010", "forwarded": False}])
        executable["imports"] = [dict(slot, iatRVA="0x2000"), dict(slot, iatRVA="0x2008")]
        plan = batch.readiness([executable, dll], {"entry": "game.exe", "truncated": False})
        self.assertEqual((plan["importSlots"], plan["uniqueImports"], plan["staticCrossModuleCandidates"]),
                         (2, 1, 2))
        self.assertEqual(plan["attachOrder"], ["lib/engine.dll"])
        self.assertEqual(plan["guestImageBytes"], 12288)
        self.assertEqual(plan["tlsModules"], ["lib/engine.dll"])
        startup = batch.module_startup_plan(executable, True, plan["imports"]["game.exe"],
                                            plan["edges"]["game.exe"], True)
        self.assertEqual(startup["localExportCandidates"], 2)
        self.assertEqual(startup["dependencies"], ["lib/engine.dll"])
        self.assertIn("full-title live IAT verification pending", startup["blockers"])
        self.assertIn("module-specific exception handlers and landing pads need execution validation", startup["blockers"])


@unittest.skipUnless(os.name == "nt" and os.environ.get("METALCITY_TEST_TITLE_AOT") == "1",
                     "requires the pinned Windows AOT toolchain")
class WindowsBatchTests(unittest.TestCase):
    def test_patched_lifter_switch_and_legacy_scalar_rounding(self):
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        batch.PRIVATE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=batch.PRIVATE) as directory:
            root = Path(directory)
            compiler = batch.patched_lifter(root, upstream, 600)
            clang = ios.find_tool("clang", llvm)
            coff = ios.find_tool("lld-link", llvm)
            original, obj = root / "probe.dll", root / "probe.obj"
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                          ios.FIXTURES / "title_switch_round_guest.s", "-o", obj])
            ios.run_tool([coff, "/dll", "/noentry", "/nodefaultlib", "/export:switch_probe",
                          "/export:round_probe", f"/out:{original}", obj])
            lift = root / "lift"
            lift.mkdir()
            log = root / "lift.log"
            batch.run([compiler, "lift-split", original, lift, "64"], log, 120)
            report = log.read_text(encoding="utf-8")
            self.assertIn("2 functions, 2 lifted, 0 stubbed", report)
            self.assertRegex(report, r"jump tables\s+1 \(1 bounded")
            exports = {item["name"]: item["rva"] for item in inspect_module(original, original.name)["exports"]}
            image = root / "image.bin"
            ios.run_tool([compiler, "flatten", original, image])
            objects = []
            for source in [*sorted(lift.glob("tu_*.c")), lift / "table.c", lift / "rt_unit.c",
                           ios.FIXTURES / "title_switch_round_host.c"]:
                obj = root / f"{source.stem}.obj"
                ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-O2", "-msse4.1",
                              "-I", lift, f"-DSWITCH_RVA={exports['switch_probe']}",
                              f"-DROUND_RVA={exports['round_probe']}", "-c", source, "-o", obj])
                objects.append(obj)
            translated = root / "lifted.dll"
            ios.run_tool([coff, "/dll", "/noentry", f"/out:{translated}", *objects,
                          "msvcrt.lib", "vcruntime.lib", "ucrt.lib"])
            oracle = """
import ctypes as c
from pathlib import Path
import struct
import sys
original, lifted = map(c.WinDLL, sys.argv[1:3])
image = c.create_string_buffer(Path(sys.argv[3]).read_bytes())
original.switch_probe.argtypes = [c.c_uint32]
lifted.switch_lifted.argtypes = [c.c_void_p, c.c_uint32]
for index, expected in enumerate((10, 20, 30, 30, 20, 10, -1)):
    assert original.switch_probe(index) == expected
    assert lifted.switch_lifted(image, index) == expected
original.round_probe.argtypes = [c.c_void_p, c.c_void_p]
lifted.round_lifted.argtypes = [c.c_void_p, c.c_void_p, c.c_void_p]
for scalar, double in ((0x3f800001, 0xbfe0000000000000), (0x80000000, 0x7ff0000000000000),
                       (0xff800000, 0x7ff8000000000034), (0x7fc01234, 0x3ff0000000000001)):
    data = c.create_string_buffer(struct.pack("<4Q", 0x1122334455667788, 0x55aa55aa55aa55aa, scalar, double))
    a, b = c.create_string_buffer(32), c.create_string_buffer(32)
    original.round_probe(data, a)
    lifted.round_lifted(image, data, b)
    assert a.raw == b.raw, (hex(scalar), hex(double), a.raw.hex(), b.raw.hex())
    assert a.raw[4:16] == data.raw[4:16] and a.raw[24:32] == data.raw[8:16]
"""
            result = subprocess.run([sys.executable, "-c", oracle, original, translated, image],
                                    capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))

    def test_shared_runtime_resume_and_packaging(self):
        llvm = Path(os.environ["METALCITY_LLVM_BIN"]).resolve()
        upstream = Path(os.environ["METALCITY_AOT_UPSTREAM"]).resolve()
        batch.PRIVATE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=batch.PRIVATE) as directory:
            root = Path(directory)
            guest, output = root / "guest", root / "output"
            guest.mkdir()
            output.mkdir()
            clang = ios.find_tool("clang", llvm)
            coff = ios.find_tool("lld-link", llvm)
            obj = root / "fixture.obj"
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-x", "assembler-with-cpp", "-c",
                          ios.FIXTURES / "aot_guest.s", "-o", obj])
            ios.run_tool([coff, "/subsystem:console", "/nodefaultlib", "/entry:metalcity_guest",
                          "/export:metalcity_guest",
                          f"/out:{guest / 'game.exe'}", obj])
            aot.generate_pe(clang, coff, guest / "control.dll")
            for attempt in range(2):
                passed = batch.build(guest, output, "game.exe", upstream, llvm, 2, 0, 60, False)
                self.assertTrue(passed, "\n".join(
                    log.read_text(encoding="utf-8", errors="replace")
                    for log in output.glob("cache/**/lift.log")))
                report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
                self.assertEqual([row["stage"] for row in report["modules"]], ["linked", "linked"])
                binaries = [output / row["relativePath"] for row in report["modules"]]
                times = [path.stat().st_mtime_ns for path in binaries]
                if attempt:
                    self.assertEqual(times, initial_times)
                initial_times = times
            batch.recompile_cached(output, "game.exe", upstream, llvm, 2, "z", 60)
            report = json.loads((output / "batch-report.json").read_text(encoding="utf-8"))
            optimized = next(row for row in report["modules"] if row["path"] == "game.exe")
            self.assertIn("-Oz", optimized["nativeConfiguration"]["flags"])
            self.assertNotEqual(output / optimized["relativePath"], binaries[-1])
            self.assertEqual(binaries[0].stat().st_mtime_ns, initial_times[0])
            generated_table = output / optimized["workDirectory"] / "table.c"
            with generated_table.open("ab") as stream:
                stream.write(b"\n")
            with self.assertRaisesRegex(ValueError, "differs from its lift receipt"):
                batch.recompile_cached(output, "game.exe", upstream, llvm, 2, "z", 60)
            generic, destination = root / "generic.ipa", root / "prepared.ipa"
            proof = root / "audit"
            audit(guest, output, proof)
            for marker in (b"", batch.MARKER, batch.MARKER + batch.STARTUP_MARKER):
                with zipfile.ZipFile(generic, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    archive.writestr(f"{ios.APP}/SSDProbe", sample_macho(library=False) + marker)
                if batch.STARTUP_MARKER not in marker:
                    with self.assertRaisesRegex(ValueError, "generic IPA"):
                        batch.package(generic, output, destination, proof / "startup-audit.json")
                else:
                    batch.package(generic, output, destination, proof / "startup-audit.json")
            with zipfile.ZipFile(destination) as archive:
                self.assertIsNone(archive.testzip())
                manifest = json.loads(archive.read(f"{ios.APP}/{batch.MANIFEST}"))
                self.assertFalse(manifest["executionEnabled"])
                self.assertEqual(manifest["runtimeABI"]["mode"], "RT_MULTI")
                self.assertFalse(manifest["runtimeABI"]["liveRegistrationVerified"])
                self.assertEqual({row["path"] for row in manifest["modules"]}, {"game.exe", "control.dll"})
                self.assertTrue(all(not row["initializationReady"] and not row["executionReady"]
                                    for row in manifest["modules"]))
                self.assertTrue(all("startupAudit" in row for row in manifest["modules"]))
                self.assertEqual({row["file"] for row in manifest["binaries"]},
                                 {"libgame.exe.dylib", "libcontrol.dll.dylib", "librt.dylib"})
            with binaries[0].open("ab") as stream:
                stream.write(b"x")
            with self.assertRaisesRegex(ValueError, "does not match"):
                batch.package(generic, output, root / "tampered.ipa")
