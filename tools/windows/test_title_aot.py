import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from analyze_title import inspect_module
import aot_fixture as aot
import ios_toolchain as ios
from title_aot import Experiment, MAX_IMAGE, run, select_module


def module(path, code=4096, image=32768, tls=False):
    return dict(path=path, imageSize=image, architecture="x86-64", tls=tls, exports=[], imports=[],
                relocations={}, exceptionDirectoryBytes=0, delayImportsPresent=False,
                iatDirectoryBytes=0, entryRVA="0x1000",
                sections=[dict(flags=0x60000000, rawSize=code, virtualSize=code)])


class AnalysisTests(unittest.TestCase):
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
