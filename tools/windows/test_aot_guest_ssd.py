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
        for large in (False, True):
            with self.subTest(large=large):
                self.check_package(large)

    def check_package(self, large):
        framework_name, exports, fixture = ssd.build_identity(large)
        marker_bytes = f"Frameworks/{framework_name}.framework/{framework_name}".encode()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            generic, library, manifest, output = (root / n for n in ("app.ipa", ssd.LIBRARY, ssd.MANIFEST, "out.ipa"))
            raw = sample_macho(install_name=f"@rpath/{framework_name}.framework/{framework_name}", export=exports)
            library.write_bytes(raw)
            provenance = {"fixture": fixture, "abiVersion": 1, "host": "win32", "upstreamRevision": ssd.aot.REVISION,
                          "libraryBytes": len(raw), "librarySHA256": hashlib.sha256(raw).hexdigest()}
            manifest.write_text(json.dumps(provenance), encoding="utf-8")
            for marker in (b"", marker_bytes):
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
                        ssd.package_guest(generic, library, manifest, output, large)
                    self.assertFalse(output.exists())
            original = generic.read_bytes()
            ssd.package_guest(generic, library, manifest, output, large)
            self.assertEqual(generic.read_bytes(), original)
            with zipfile.ZipFile(output) as archive:
                framework = f"{ios.APP}/Frameworks/{framework_name}.framework"
                self.assertEqual(archive.read(f"{framework}/{framework_name}"), raw)
                self.assertEqual(json.loads(archive.read(f"{framework}/AOTManifest.json")), provenance)
                self.assertIsNone(archive.testzip())
            synthetic_game = ios.FIXTURES / "synthetic-xbox-game"
            prepared = root / "prepared.ipa"
            if large:
                with self.assertRaisesRegex(ValueError, "short synthetic"):
                    ssd.package_guest(generic, library, manifest, prepared, large, synthetic_game)
                self.assertFalse(prepared.exists())
                return
            with self.assertRaisesRegex(ValueError, "predates"):
                ssd.package_guest(generic, library, manifest, prepared, game_folder=synthetic_game)
            self.assertFalse(prepared.exists())
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }))
                archive.writestr(f"{ios.APP}/SSDProbe", sample_macho(library=False) + b"synthetic-guest-ssd")
            original = generic.read_bytes()
            result = ssd.package_guest(generic, library, manifest, prepared, game_folder=synthetic_game)
            self.assertEqual(generic.read_bytes(), original)
            self.assertEqual(result["game"]["id"], "MetalCity.SyntheticXboxGame")
            with zipfile.ZipFile(prepared) as archive:
                record = json.loads(archive.read(ios.PREPARATION))
                self.assertEqual(record["schemaVersion"], 2)
                self.assertEqual(record["kind"], "synthetic-guest-ssd")
                self.assertEqual(record["game"], result["game"])
                self.assertEqual(record["runtimeABI"], 1)
                self.assertEqual(record["entryPoint"], "metalcity_guest_ssd_run")
                self.assertEqual(record["assetFile"], "metalcity-ssd-test.bin")
                self.assertEqual(record["modules"], [{
                    "name": framework_name, "bundleIdentifier": "dev.metalcity.ssdprobe.guest-ssd",
                    "unsignedSHA256": provenance["librarySHA256"],
                }])
                self.assertFalse(any(name.endswith(("appxmanifest.xml", record["assetFile"])) for name in archive.namelist()))
            wrong_game = root / "other-game"
            wrong_game.mkdir()
            appx = (synthetic_game / "appxmanifest.xml").read_text(encoding="utf-8")
            (wrong_game / "appxmanifest.xml").write_text(appx.replace(result["game"]["id"], "MetalCity.Other"), encoding="utf-8")
            rejected = root / "rejected.ipa"
            with self.assertRaisesRegex(ValueError, "synthetic Xbox fixture identity"):
                ssd.package_guest(generic, library, manifest, rejected, game_folder=wrong_game)
            self.assertFalse(rejected.exists())
