import json
from io import BytesIO
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import unittest

from analyze_title import inspect_module, PE
import aot_fixture as aot
import aot_multimodule as multi
import ios_toolchain as ios
from title_aot import Experiment, MAX_IMAGE, run, select_module
from title_import_resolver import ImportResolver
import title_inspection


def module(path, code=4096, image=32768, tls=False):
    return dict(path=path, imageSize=image, architecture="x86-64", tls=tls, exports=[], imports=[],
                relocations={}, exceptionDirectoryBytes=0, delayImportsPresent=False,
                iatDirectoryBytes=0, entryRVA="0x1000",
                sections=[dict(flags=0x60000000, rawSize=code, virtualSize=code)])


class AnalysisTests(unittest.TestCase):
    def test_import_adapter_requires_exact_module_and_named_signature(self):
        cases = [
            ("VCRUNTIME140.dll", "memcpy", "local export candidate", "bounded memcpy adapter"),
            ("VCRUNTIME140.dll", "Memcpy", "missing symbol", "missing symbol"),
            ("VCRUNTIME140.dll", "#61", "local export candidate", "provider not registered with verified ABI"),
            ("other.dll", "memcpy", "missing dependency", "missing dependency"),
            ("api-ms-win-crt-string-l1-1-0.dll", "memcpy", "API-set mapping unverified", "Xbox API-set mapping unverified"),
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
            definition = parent / "provider.def"
            library = parent / "provider.lib"
            definition.write_text("LIBRARY VCRUNTIME140.dll\nEXPORTS\n memcpy\n synthetic_unknown\n", encoding="ascii")
            ios.run_tool([linker, "/lib", "/machine:x64", f"/def:{definition}", f"/out:{library}"])
            ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                          ios.FIXTURES / "title_binding_guest.s", "-o", obj])
            ios.run_tool([linker, "/nodefaultlib", "/timestamp:0", "/entry:binding_run",
                          "/subsystem:console", "/export:binding_run", f"/out:{guest}", obj, library])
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
                                                   relocations=module["relocations"], importSlots=2), imports=bindings)
            self.assertTrue(run(experiment, guest, dict(path=guest.name, sha256=digest), compiler, upstream, llvm, None),
                            experiment.report)
            output = parent / "prepared"
            title_inspection.prepare(guest, prior, output, upstream, llvm)
            report = json.loads((output / "private-inspection.json").read_text())
            self.assertEqual(report["schemaVersion"], 2)
            counts = report["importCounts"]
            self.assertEqual((counts["discovered"], counts["classified"], counts["supported"], counts["unresolved"]),
                             (2, 2, 1, 1))
            self.assertIsNone(counts["bound"])
            rows = {row["function"]: row for row in report["imports"]}
            self.assertEqual(rows["memcpy"]["provider"], "MetalCity title_copy_import")
            self.assertIsNotNone(rows["synthetic_unknown"]["remainingBlocker"])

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
