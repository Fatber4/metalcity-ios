import hashlib
import json
from pathlib import Path
import plistlib
import stat
import tempfile
import unittest
import zipfile

import aot_runtime as runtime
from test_ios_toolchain import sample_macho


class RuntimePackagingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.generic = root / "generic.ipa"
        self.output = root / "runtime.ipa"
        self.library = root / runtime.LIBRARY
        self.manifest = root / runtime.MANIFEST
        self.app = "Payload/SSDProbe.app"
        self.v1 = f"{self.app}/Frameworks/MetalCityAOT.framework/MetalCityAOT"
        with zipfile.ZipFile(self.generic, "w") as archive:
            archive.writestr(f"{self.app}/Info.plist", plistlib.dumps({
                "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
            }))
            executable = zipfile.ZipInfo(f"{self.app}/SSDProbe")
            executable.create_system = 3
            executable.external_attr = (stat.S_IFREG | 0o755) << 16
            archive.writestr(executable, sample_macho(library=False))
            archive.writestr(self.v1, b"preserve ABI v1 framework")

    def prepare_fixture(self, manifest_fields=None, **macho):
        raw = sample_macho(install_name=runtime.INSTALL_NAME, export=runtime.EXPORTS, **macho)
        self.library.write_bytes(raw)
        values = {
            "fixture": runtime.FIXTURE, "abiVersion": runtime.ABI_VERSION, "host": "win32",
            "upstreamRevision": runtime.aot.REVISION, "guestSHA256": "1" * 64,
            "librarySHA256": hashlib.sha256(raw).hexdigest(), "libraryBytes": len(raw),
        }
        self.manifest.write_text(json.dumps(values | (manifest_fields or {})), encoding="utf-8")

    def package(self):
        return runtime.package(self.generic, self.library, self.manifest, self.output)

    def test_runtime_package_preserves_original_and_v1(self):
        self.prepare_fixture()
        original = self.generic.read_bytes()
        self.package()
        self.assertEqual(self.generic.read_bytes(), original)
        with zipfile.ZipFile(self.output) as archive:
            framework = f"{self.app}/Frameworks/{runtime.FRAMEWORK}.framework"
            self.assertEqual(archive.read(self.v1), b"preserve ABI v1 framework")
            self.assertEqual(archive.read(f"{framework}/{runtime.FRAMEWORK}"), self.library.read_bytes())
            self.assertEqual(json.loads(archive.read(f"{framework}/AOTManifest.json"))["abiVersion"], 2)

    def test_rejects_bad_abi_platform_architecture_and_hash(self):
        for manifest, macho, message in (
            ({"abiVersion": 1}, {}, "ABI v2"),
            ({}, {"cpu": 0x01000007}, "ARM64"),
            ({}, {"platform": 7}, "iOS device"),
            ({"librarySHA256": "0" * 64}, {}, "does not describe"),
        ):
            with self.subTest(manifest=manifest, macho=macho):
                self.prepare_fixture(manifest, **macho)
                with self.assertRaisesRegex(ValueError, message):
                    self.package()
                self.assertFalse(self.output.exists())

    def test_bad_ipa_leaves_no_output(self):
        self.prepare_fixture()
        self.generic.write_bytes(b"not an IPA")
        with self.assertRaises(zipfile.BadZipFile):
            self.package()
        self.assertFalse(self.output.exists())
