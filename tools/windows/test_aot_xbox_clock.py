import hashlib
import json
from pathlib import Path
import plistlib
import stat
import struct
import tempfile
import unittest
import zipfile

import aot_xbox_clock as clock
import ios_toolchain as ios
from test_ios_toolchain import sample_macho


class XboxClockTests(unittest.TestCase):
    def test_import_allowlist_rejects_unknown_module_and_signature(self):
        image = bytearray(512)
        spans = {b".rdata": (16, 496)}
        directories = {1: (32, 40), 12: (128, 32)}
        struct.pack_into("<5I", image, 32, 96, 0, 0, 80, 128)
        image[80:93] = b"KERNEL32.dll\0"
        for index, name in enumerate(clock.APIS):
            name_rva = 180 + 40 * index
            data = name.encode() + b"\0"
            image[name_rva + 2:name_rva + 2 + len(data)] = data
            for table in (96, 128):
                struct.pack_into("<Q", image, table + 8 * index, name_rva)
        self.assertEqual(clock.named_clock_imports(image, spans, directories)[1],
                         dict(zip(clock.APIS, (128, 136, 144))))
        image[80] = ord("X")
        with self.assertRaisesRegex(ValueError, "DLL"):
            clock.named_clock_imports(image, spans, directories)
        image[80] = ord("K")
        image[182] = ord("X")
        with self.assertRaisesRegex(ValueError, "import"):
            clock.named_clock_imports(image, spans, directories)
        for table in (96, 128):
            struct.pack_into("<Q", image, table, 1 << 63)
        with self.assertRaises(ValueError):
            clock.named_clock_imports(image, spans, directories)

    def test_package_validates_app_marker_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generic, library, manifest, output = (root / n for n in ("app.ipa", clock.LIBRARY, clock.MANIFEST, "out.ipa"))
            raw = sample_macho(install_name=clock.INSTALL, export=clock.EXPORTS)
            library.write_bytes(raw)
            manifest.write_text(json.dumps({
                "fixture": clock.FIXTURE, "abiVersion": 1, "upstreamRevision": clock.aot.REVISION,
                "libraryBytes": len(raw), "librarySHA256": hashlib.sha256(raw).hexdigest(),
            }), encoding="utf-8")
            framework = f"Frameworks/{clock.FRAMEWORK}.framework/{clock.FRAMEWORK}"
            for marker in (b"", framework.encode()):
                with zipfile.ZipFile(generic, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    info = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o755) << 16
                    archive.writestr(info, sample_macho(library=False) + marker)
                if not marker:
                    with self.assertRaisesRegex(ValueError, "predates"):
                        clock.package(generic, library, manifest, output)
            original = generic.read_bytes()
            clock.package(generic, library, manifest, output)
            self.assertEqual(generic.read_bytes(), original)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read(f"{ios.APP}/{framework}"), raw)
