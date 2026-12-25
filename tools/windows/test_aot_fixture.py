import hashlib
import json
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest
import zipfile

import aot_fixture as aot
import ios_toolchain as ios
from test_ios_toolchain import sample_macho


class FixtureTests(unittest.TestCase):
    def test_reference_cases_match_the_device_expectations(self):
        self.assertEqual([aot.expected(*case) for case in aot.CASES], [7, 268, 292, 145, 16, 2147485767])

    def test_pe_rejects_wrong_architecture_and_imports(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "guest.dll"
            binary = bytearray(328)
            binary[:2] = b"MZ"
            struct.pack_into("<I", binary, 0x3C, 64)
            binary[64:68] = b"PE\0\0"
            struct.pack_into("<HHIIIHH", binary, 68, 0x8664, 0, 0, 0, 0, 240, 0x2000)
            struct.pack_into("<H", binary, 88, 0x20B)
            struct.pack_into("<I", binary, 88 + 56, 16384)
            struct.pack_into("<I", binary, 88 + 108, 16)
            path.write_bytes(binary)
            self.assertEqual(aot.validate_pe(path), 16384)
            struct.pack_into("<H", binary, 68, 0xAA64)
            path.write_bytes(binary)
            with self.assertRaisesRegex(ValueError, "AMD64"):
                aot.validate_pe(path)
            struct.pack_into("<H", binary, 68, 0x8664)
            struct.pack_into("<II", binary, 88 + 112 + 8, 4096, 32)
            path.write_bytes(binary)
            with self.assertRaisesRegex(ValueError, "external imports"):
                aot.validate_pe(path)


class AOTPackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.generic = root / "generic.ipa"
        self.module = root / aot.LIBRARY
        self.manifest = root / aot.MANIFEST
        self.output = root / "aot.ipa"
        with zipfile.ZipFile(self.generic, "w") as archive:
            archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
            }))
            archive.writestr(f"{ios.APP}/SSDProbe", sample_macho(library=False))
            archive.writestr(ios.EMBEDDED_LIBRARY, b"preserve the C control")

    def write_inputs(self, *, changed=None, **options):
        data = sample_macho(install_name=aot.INSTALL_NAME, export=options.pop("export", aot.EXPORTS), **options)
        self.module.write_bytes(data)
        manifest = {
            "fixture": aot.FIXTURE, "abiVersion": aot.ABI_VERSION, "upstreamRevision": aot.REVISION, "host": "win32",
            "guestSHA256": "a" * 64, "librarySHA256": hashlib.sha256(data).hexdigest(), "libraryBytes": len(data),
        }
        manifest.update(changed or {})
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")

    def test_package_adds_the_manifest_and_preserves_c_control(self):
        self.write_inputs()
        report = aot.package(self.generic, self.module, self.manifest, self.output)
        with zipfile.ZipFile(self.output) as result:
            self.assertEqual(result.read(report["embedded"]), self.module.read_bytes())
            self.assertEqual(result.read(ios.EMBEDDED_LIBRARY), b"preserve the C control")
            directory = report["embedded"].rsplit("/", 1)[0]
            self.assertEqual(json.loads(result.read(f"{directory}/AOTManifest.json"))["abiVersion"], 1)

    def test_package_rejects_wrong_provenance(self):
        for change in ({"host": "darwin"}, {"abiVersion": 2}, {"librarySHA256": "bad"}):
            with self.subTest(change=change):
                self.write_inputs(changed=change)
                with self.assertRaises(ValueError):
                    aot.package(self.generic, self.module, self.manifest, self.output)
                self.assertFalse(self.output.exists())

    def test_package_rejects_incompatible_module(self):
        for options, message in (
            ({"cpu": 0x01000007}, "ARM64"),
            ({"platform": 7}, "iOS device"),
            ({"export": aot.EXPORTS[0]}, "Missing regular export"),
            ({"dependency": "@rpath/runtime.dylib"}, "Expected only the required"),
        ):
            with self.subTest(options=options):
                self.write_inputs(**options)
                with self.assertRaisesRegex(ValueError, message):
                    aot.package(self.generic, self.module, self.manifest, self.output)


if __name__ == "__main__":
    unittest.main()
