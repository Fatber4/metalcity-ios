import io
import os
from pathlib import Path
import tempfile
import sys
import unittest

from analyze_title import PE, analyze, inspect_module
from ios_toolchain import find_tool, run_tool
from title_import_resolver import ImportResolver, MAX_FORWARDERS


def module(path, *exports):
    return {"path": path, "architecture": "x86-64", "exports": exports}


def export(name, ordinal, forwarder=None):
    return {"name": name, "ordinal": ordinal, "rva": 0x2000, "forwarded": forwarder is not None,
            "forwarder": forwarder}


class ResolverTests(unittest.TestCase):
    def test_chain_to_ordinal(self):
        resolver = ImportResolver([
            module("outer.dll", export("Open", 1, "MIDDLE.DLL.Work")),
            module("middle.dll", export("Work", 4, "leaf.#7")),
            module("leaf.dll", export(None, 7)),
        ])
        result = resolver.resolve("OUTER", "Open")
        self.assertEqual(result["status"], "local export candidate")
        self.assertEqual(result["target"], "leaf.dll")
        self.assertEqual(result["ordinal"], 7)
        self.assertEqual(result["paths"], ["outer.dll", "middle.dll", "leaf.dll"])

    def test_cycles_and_errors(self):
        resolver = ImportResolver([
            module("outer.dll", export("A", 1, "inner.B"), export("Bad", 2, "inner.#65536")),
            module("inner.dll", export("B", 1, "OUTER.dll.A")),
        ])
        for dll, symbol, status in (
            ("outer", "A", "forwarder cycle"),
            ("outer", "Bad", "invalid forwarder"),
            ("outer", "Missing", "local export missing"),
            ("absent", "#7", "missing module"),
            ("../inner", "B", "invalid module name"),
            ("api-ms-win-core-other-l1-1-0", "B", "API-set mapping unverified"),
        ):
            with self.subTest(dll=dll, symbol=symbol):
                self.assertEqual(resolver.resolve(dll, symbol)["status"], status)

    def test_forwarder_limit(self):
        resolver = ImportResolver([
            module(f"m{i}.dll", export("A", 1, f"m{i + 1}.A"))
            for i in range(MAX_FORWARDERS + 2)
        ])
        self.assertEqual(resolver.resolve("m0", "A")["status"], "forwarder depth limit")


@unittest.skipUnless(os.environ.get("METALCITY_LLVM_BIN"), "LLVM fixture toolchain not configured")
class LinkedFixtureTests(unittest.TestCase):
    def test_linked_pe_chain_ordinal_import_and_exported_data(self):
        llvm = Path(os.environ["METALCITY_LLVM_BIN"])
        clang, linker = (find_tool(tool, llvm) for tool in ("clang", "lld-link"))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game_dir = root / "input"
            game_dir.mkdir()

            def assemble(name, assembly):
                source = root / f"{name}.s"
                obj = root / f"{name}.obj"
                source.write_text(assembly, encoding="ascii")
                run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c", source, "-o", obj])
                return obj

            def link_dll(name, base, obj, *options):
                target = game_dir / f"{name}.dll"
                lib = root / f"{name}.lib"
                run_tool([linker, "/dll", "/noentry", "/nodefaultlib", f"/base:{base}",
                          f"/out:{target}", f"/implib:{lib}", *options, obj])
                return lib

            data = assemble("data", ".data\n.globl data_anchor\ndata_anchor:\n.quad data_anchor\n")
            leaf = link_dll("leaf", "0x180000000", data, "/export:data_anchor,@7,NONAME,DATA")
            middle_code = assemble("middle", ".text\n.globl probe\nprobe:\nmovq __imp_data_anchor(%rip), %rax\nretq\n")
            link_dll("middle", "0x181000000", middle_code, leaf, "/export:step=leaf.#7", "/export:probe")
            outer = link_dll("outer", "0x182000000", data, "/export:open=middle.step")
            game_code = assemble("game", ".text\n.globl start\nstart:\njmpq *__imp_open(%rip)\n")
            game = game_dir / "game.exe"
            run_tool([linker, "/nodefaultlib", "/entry:start", "/subsystem:console", "/base:0x140000000",
                      f"/out:{game}", game_code, outer])

            report = analyze(game_dir, root / "report")
            self.assertEqual(report["errors"], [])
            modules = {m["path"]: m for m in report["modules"]}
            self.assertEqual(len({m["imageBase"] for m in modules.values()}), 4)
            self.assertEqual(modules["game.exe"]["imports"][0]["function"], "open")
            self.assertEqual(modules["middle.dll"]["imports"][0]["function"], "#7")
            self.assertEqual(modules["leaf.dll"]["relocations"]["10"], 1)
            binding = ImportResolver(modules.values()).resolve("outer.dll", "open")
            self.assertEqual(binding["paths"], ["outer.dll", "middle.dll", "leaf.dll"])
            self.assertEqual(binding["status"], "local export candidate")
            leaf_image = inspect_module(game_dir / "leaf.dll", "leaf.dll")
            self.assertEqual(binding["rva"], leaf_image["exports"][0]["rva"])
            self.assertIn("Reachable modules: 4", (root / "report/title-report.md").read_text())

            corrupted = bytearray((game_dir / "outer.dll").read_bytes())
            with io.BytesIO(corrupted) as stream:
                parsed = PE(stream, len(corrupted))
                directory, size = parsed.directory(0)
                export_rva = parsed.inventory()["exports"][0]["rva"]
                forwarder_start = parsed.offset(export_rva, directory + size - export_rva)
                for byte in range(forwarder_start, forwarder_start + directory + size - export_rva):
                    corrupted[byte] = ord("x")
            with io.BytesIO(corrupted) as stream:
                with self.assertRaisesRegex(ValueError, "Unterminated PE string"):
                    PE(stream, len(corrupted)).inventory()

            if os.name == "nt":
                # Load only the generated project fixture in a child process.
                check = """
import ctypes
import os
from pathlib import Path
import sys
folder = Path(sys.argv[1])
with os.add_dll_directory(str(folder)):
    outer = ctypes.WinDLL(str(folder / "outer.dll"))
    anchor = ctypes.c_void_p.in_dll(outer, "open")
    assert anchor.value == ctypes.addressof(anchor), "forwarded data relocation disagrees"
"""
                run_tool([sys.executable, "-c", check, game_dir])
