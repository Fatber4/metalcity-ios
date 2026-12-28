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

    def test_tls_validates_initialized_data_index_and_callback_code(self):
        pe = object.__new__(PE)
        pe.base, pe.image_size, pe.headers = 0x140000000, 0x3000, 0
        pe.dirs = [(0, 0)] * 9 + [(0x1000, 40)]
        pe.sections = [
            {"rva": 0x1000, "rawSize": 512, "rawOffset": 0, "virtualSize": 512, "flags": 0xc0000000},
            {"rva": 0x2000, "rawSize": 512, "rawOffset": 512, "virtualSize": 512, "flags": 0x60000000},
        ]
        data = bytearray(1024)
        pe.size = len(data)
        struct.pack_into("<QQQQII", data, 0, pe.base + 0x1030, pe.base + 0x1038, pe.base + 0x1040,
                         pe.base + 0x1050, 16, 5 << 20)
        struct.pack_into("<QQ", data, 0x50, pe.base + 0x2008, 0)
        pe.stream = io.BytesIO(data)
        self.assertEqual(pe.tls_plan(), dict(templateRVA=0x1030, templateBytes=8, zeroFillBytes=16,
                                            indexRVA=0x1040, alignment=16, callbackRVAs=[0x2008]))
        struct.pack_into("<Q", data, 0x50, pe.base + 0x1010)
        pe.stream = io.BytesIO(data)
        with self.assertRaisesRegex(ValueError, "callback target"):
            pe.tls_plan()

    def test_delay_thunks_keep_ordinals_and_slots(self):
        pe = object.__new__(PE)
        pe.image_size, pe.headers = 0x2000, 0
        pe.dirs = [(0, 0)] * 13 + [(0x1000, 64)]
        pe.sections = [{"rva": 0x1000, "rawSize": 512, "rawOffset": 0}]
        data = bytearray(512)
        pe.size = len(data)
        struct.pack_into("<8I", data, 0, 1, 0x1040, 0, 0x1050, 0x1070, 0, 0, 0)
        data[0x40:0x49] = b"demo.dll\0"
        struct.pack_into("<QQQ", data, 0x70, 0x8000000000000032, 0x1090, 0)
        data[0x92:0x97] = b"Open\0"
        pe.stream = io.BytesIO(data)
        self.assertEqual(pe.delay_imports(), [
            dict(module="demo.dll", function="#50", iatRVA=0x1050),
            dict(module="demo.dll", function="Open", iatRVA=0x1058),
        ])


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
