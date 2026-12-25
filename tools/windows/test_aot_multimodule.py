import hashlib
import json
from pathlib import Path
import plistlib
import stat
import struct
import tempfile
import unittest
import zipfile

import aot_multimodule as multi
from test_ios_toolchain import sample_macho


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        self.image = bytearray(256)
        self.spans = {b".text": (16, 16), b".rdata": (64, 192)}
        self.directories = [(0, 0)] * 16

    def test_import_reads_name_and_iat_and_rejects_ordinal(self):
        self.directories[1] = (64, 40)
        self.directories[12] = (120, 16)
        struct.pack_into("<IIIII", self.image, 64, 104, 0, 0, 136, 120)
        struct.pack_into("<QQQQ", self.image, 104, 152, 0, 152, 0)
        self.image[136:147] = b"engine.dll\0"
        self.image[154:171] = b"engine_transform\0"
        self.assertEqual(multi.runtime.named_import(self.image, self.spans, self.directories),
                         ("engine.dll", "engine_transform", 120))
        struct.pack_into("<Q", self.image, 104, 0x8000000000000001)
        with self.assertRaises(ValueError):
            multi.runtime.named_import(self.image, self.spans, self.directories)

    def test_export_reads_named_code_and_rejects_bad_ordinal_and_forwarder(self):
        self.directories[0] = (64, 100)
        struct.pack_into("<IIHHIIIIIII", self.image, 64, 0, 0, 0, 0, 120, 1, 1, 1, 104, 108, 112)
        struct.pack_into("<IIH", self.image, 104, 16, 136, 0)
        self.image[120:131] = b"engine.dll\0"
        self.image[136:153] = b"engine_transform\0"
        self.assertEqual(multi.named_export(self.image, self.spans, self.directories),
                         ("engine.dll", "engine_transform", 16))
        struct.pack_into("<H", self.image, 112, 1)
        with self.assertRaisesRegex(ValueError, "ordinal"):
            multi.named_export(self.image, self.spans, self.directories)
        struct.pack_into("<IIH", self.image, 104, 136, 136, 0)
        with self.assertRaisesRegex(ValueError, "text"):
            multi.named_export(self.image, self.spans, self.directories)


class PackagingTests(unittest.TestCase):
    def test_checks_abi_two_module_provenance_and_arm64_platform(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            generic, library, manifest, output = (root / path for path in ("base.ipa", "lib", "manifest.json", "test.ipa"))
            app = "Payload/SSDProbe.app"
            previous = f"{app}/Frameworks/MetalCityAOTRuntime.framework/MetalCityAOTRuntime"
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr(f"{app}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }))
                info = zipfile.ZipInfo(f"{app}/SSDProbe")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o755) << 16
                archive.writestr(info, sample_macho(library=False))
                archive.writestr(previous, b"preserve v2 framework")
            original = generic.read_bytes()
            raw = sample_macho(install_name=multi.INSTALL_NAME, export=multi.EXPORTS)
            library.write_bytes(raw)
            modules = [{"module": name, "peSHA256": "1" * 64} for name in ("game.exe", "engine.dll")]
            metadata = {
                "fixture": multi.FIXTURE, "abiVersion": multi.ABI, "host": "win32", "upstreamRevision": multi.aot.REVISION,
                "modules": modules, "libraryBytes": len(raw), "librarySHA256": hashlib.sha256(raw).hexdigest(),
            }
            for fields, message in (({"abiVersion": 2}, "ABI v3"), ({"modules": modules[:1]}, "two-module")):
                with self.subTest(fields=fields):
                    manifest.write_text(json.dumps(metadata | fields), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message):
                        multi.package(generic, library, manifest, output)
                    self.assertFalse(output.exists())
            wrong = sample_macho(install_name=multi.INSTALL_NAME, export=multi.EXPORTS, platform=7)
            manifest.write_text(json.dumps(metadata), encoding="utf-8")
            library.write_bytes(wrong)
            with self.assertRaisesRegex(ValueError, "iOS device"):
                multi.package(generic, library, manifest, output)
            self.assertFalse(output.exists())
            library.write_bytes(raw)
            multi.package(generic, library, manifest, output)
            self.assertEqual(generic.read_bytes(), original)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read(previous), b"preserve v2 framework")
                self.assertEqual(archive.read(f"{app}/Frameworks/{multi.FRAMEWORK}.framework/{multi.FRAMEWORK}"), raw)
