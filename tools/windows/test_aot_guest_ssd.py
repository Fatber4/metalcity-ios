import hashlib
import json
from pathlib import Path
import plistlib
import stat
import tempfile
import unittest
import zipfile

import aot_guest_ssd as ssd
import ios_toolchain as ios
from test_ios_toolchain import sample_macho


class GuestSSDPackagingTests(unittest.TestCase):
    def test_guest_packaging_preserves_generic_and_rejects_stale_app(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            generic, library, manifest, output = (root / n for n in ("app.ipa", ssd.LIBRARY, ssd.MANIFEST, "out.ipa"))
            raw = sample_macho(install_name=ssd.INSTALL_NAME, export=ssd.EXPORTS)
            library.write_bytes(raw)
            provenance = {"fixture": ssd.FIXTURE, "abiVersion": 1, "host": "win32", "upstreamRevision": ssd.aot.REVISION,
                          "libraryBytes": len(raw), "librarySHA256": hashlib.sha256(raw).hexdigest()}
            manifest.write_text(json.dumps(provenance), encoding="utf-8")
            for marker in (b"", ssd.APP_MARKER):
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
                        ssd.package_guest(generic, library, manifest, output)
                    self.assertFalse(output.exists())
            original = generic.read_bytes()
            ssd.package_guest(generic, library, manifest, output)
            self.assertEqual(generic.read_bytes(), original)
            with zipfile.ZipFile(output) as archive:
                framework = f"{ios.APP}/Frameworks/{ssd.FRAMEWORK}.framework"
                self.assertEqual(archive.read(f"{framework}/{ssd.FRAMEWORK}"), raw)
                self.assertEqual(json.loads(archive.read(f"{framework}/AOTManifest.json")), provenance)
                self.assertIsNone(archive.testzip())
