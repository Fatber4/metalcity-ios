import io
import struct
import unittest

from analyze_title import PE, dependency_report
from title_import_resolver import ImportResolver


class InventoryTests(unittest.TestCase):
    def test_bad_header(self):
        with self.assertRaises(ValueError):
            PE(io.BytesIO(b"XX"), 2)

    def test_minimal_pe(self):
        data = bytearray(512)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 0x3c, 64)
        data[64:68] = b"PE\0\0"
        struct.pack_into("<HHIIIHH", data, 68, 0x8664, 0, 0, 0, 0, 112, 0)
        struct.pack_into("<H", data, 88, 0x20b)
        struct.pack_into("<Q", data, 112, 0x140000000)
        result = PE(io.BytesIO(data), len(data)).inventory()
        self.assertEqual(result["architecture"], "x86-64")
        self.assertEqual(result["imports"], [])

    def test_classification(self):
        resolver = ImportResolver([])
        self.assertEqual(resolver.resolve("KERNEL32.dll", "GetTickCount64")["status"], "implemented with limitations")
        self.assertEqual(resolver.resolve("xbox.dll", "GetTickCount64")["status"], "missing module")
        self.assertEqual(resolver.resolve("a.dll", "#12")["status"], "missing module")


class DependencyTests(unittest.TestCase):
    @staticmethod
    def module(path, imports=(), exports=()):
        return {
            "path": path, "architecture": "x86-64",
            "imports": [{"module": name, "function": function} for name, function in imports],
            "exports": list(exports), "tls": False, "delayImportsPresent": False,
            "exceptionDirectoryBytes": 0, "relocations": {},
        }

    def test_traces_cycle_and_ordinal_with_distinct_import_depths(self):
        main = self.module("game.exe", [("Helper.DLL", "#1"), ("system.dll", "Open")])
        helper = self.module("redist/helper.dll", [("game.exe", "Run"), ("system.dll", "Read")],
                             [{"ordinal": 1, "name": None, "forwarded": False}])
        report = dependency_report([main, helper])
        self.assertEqual([(m["path"], m["depth"], m["via"]) for m in report["modules"]],
                         [("game.exe", 0, None), ("redist/helper.dll", 1, "game.exe")])
        by_function = {item["function"]: item for item in report["imports"]}
        self.assertEqual(by_function["#1"]["status"], "local export candidate")
        self.assertEqual(by_function["Open"]["minimumDepth"], 0)
        self.assertEqual(by_function["Read"]["minimumDepth"], 1)

    def test_handles_ambiguous_names_and_separates_api_set_candidates(self):
        main = self.module("game.exe", [("worker.dll", "Call"),
                           ("api-ms-win-core-profile-l1-1-0.dll", "QueryPerformanceCounter"),
                           ("api-ms-win-core-profile-l9-1-0.dll", "QueryPerformanceCounter")])
        report = dependency_report([main, self.module("one/worker.dll"), self.module("two/worker.dll")])
        self.assertEqual(len(report["modules"]), 1)
        self.assertEqual({i["status"] for i in report["imports"]}, {
            "ambiguous local module", "clock API-set candidate; Xbox mapping unverified",
            "API-set mapping unverified",
        })

    def test_requires_selection_when_multiple_executables_exist(self):
        modules = [self.module("game.exe"), self.module("tools/helper.exe")]
        self.assertIsNone(dependency_report(modules)["entry"])
        self.assertEqual(dependency_report(modules, r"TOOLS\helper.exe")["entry"], "tools/helper.exe")
        with self.assertRaises(ValueError):
            dependency_report(modules, "unknown.exe")


if __name__ == "__main__":
    unittest.main()
