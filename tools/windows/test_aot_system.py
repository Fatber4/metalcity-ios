import hashlib
import json
from pathlib import Path
import plistlib
import stat
import tempfile
import unittest
import zipfile

import aot_system as system
import ios_toolchain as ios
from test_ios_toolchain import sample_macho


class SystemPackagingTests(unittest.TestCase):
    def test_system_framework_preserves_generic_and_rejects_bad_platform(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            generic, library, output = (root / name for name in ("generic.ipa", "system.dylib", "output.ipa"))
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }))
                info = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o755) << 16
                archive.writestr(info, sample_macho(library=False))
            install = f"@rpath/{system.FRAMEWORK}.framework/{system.FRAMEWORK}"
            options = dict(expected_install_name=install, required_exports=system.EXPORTS)
            wrong = sample_macho(install_name=install, export=system.EXPORTS, platform=7)
            with self.assertRaisesRegex(ValueError, "iOS device"):
                ios.inspect_macho(wrong, **options)
            raw = sample_macho(install_name=install, export=system.EXPORTS)
            library.write_bytes(raw)
            manifest = {"libraryBytes": len(raw), "librarySHA256": hashlib.sha256(raw).hexdigest()}
            original = generic.read_bytes()
            ios.package(generic, library, output, executable_name=system.FRAMEWORK, bundle_suffix="system-probe",
                        required_exports=system.EXPORTS, provenance=manifest)
            self.assertEqual(generic.read_bytes(), original)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read(f"{ios.APP}/Frameworks/{system.FRAMEWORK}.framework/{system.FRAMEWORK}"), raw)
