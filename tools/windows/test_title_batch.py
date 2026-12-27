import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
import zipfile

import aot_fixture as aot
import ios_toolchain as ios
import title_batch as batch

from test_ios_toolchain import sample_macho


class BatchTests(unittest.TestCase):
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


@unittest.skipUnless(os.name == "nt" and os.environ.get("METALCITY_TEST_TITLE_AOT") == "1",
                     "requires the pinned Windows AOT toolchain")
class WindowsBatchTests(unittest.TestCase):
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
            generic, destination = root / "generic.ipa", root / "prepared.ipa"
            for marker in (b"", batch.MARKER):
                with zipfile.ZipFile(generic, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    archive.writestr(f"{ios.APP}/SSDProbe", sample_macho(library=False) + marker)
                if not marker:
                    with self.assertRaisesRegex(ValueError, "generic IPA"):
                        batch.package(generic, output, destination)
                else:
                    batch.package(generic, output, destination)
            with zipfile.ZipFile(destination) as archive:
                self.assertIsNone(archive.testzip())
                manifest = json.loads(archive.read(f"{ios.APP}/{batch.MANIFEST}"))
                self.assertFalse(manifest["executionEnabled"])
                self.assertEqual({row["file"] for row in manifest["binaries"]},
                                 {"libgame.exe.dylib", "libcontrol.dll.dylib", "librt.dylib"})
            with binaries[0].open("ab") as stream:
                stream.write(b"x")
            with self.assertRaisesRegex(ValueError, "does not match"):
                batch.package(generic, output, root / "tampered.ipa")
