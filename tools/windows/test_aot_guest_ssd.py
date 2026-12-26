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
            if large:
                provenance.update({"import": "metalcity_guest_file.dll!metalcity_guest_file_call",
                                   "importSignature": "u64(u64,u64,u64,u64)"})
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
            kind = b"synthetic-guest-streaming" if large else b"synthetic-guest-ssd"
            with self.assertRaisesRegex(ValueError, "predates"):
                ssd.package_guest(generic, library, manifest, prepared, large=large, game_folder=synthetic_game)
            self.assertFalse(prepared.exists())
            with zipfile.ZipFile(generic, "w") as archive:
                archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }))
                archive.writestr(f"{ios.APP}/SSDProbe", sample_macho(library=False) + kind)
            original = generic.read_bytes()
            if large:
                manifest.write_text(json.dumps({**provenance, "import": "wrong!import"}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "import provenance mismatch"):
                    ssd.package_guest(generic, library, manifest, prepared, large, synthetic_game)
                self.assertFalse(prepared.exists())
                manifest.write_text(json.dumps(provenance), encoding="utf-8")
            result = ssd.package_guest(generic, library, manifest, prepared, large=large, game_folder=synthetic_game)
            self.assertEqual(generic.read_bytes(), original)
            self.assertEqual(result["game"]["id"], "MetalCity.SyntheticXboxGame")
            with zipfile.ZipFile(prepared) as archive:
                record = json.loads(archive.read(ios.PREPARATION))
                self.assertEqual(record["schemaVersion"], 3 if large else 2)
                self.assertEqual(record["kind"], kind.decode())
                self.assertEqual(record["game"], result["game"])
                self.assertEqual(record["runtimeABI"], 1)
                self.assertEqual(record["entryPoint"], exports[1].decode()[1:])
                self.assertEqual(record["assetFile"], "metalcity-large-stream.bin" if large else "metalcity-ssd-test.bin")
                if large:
                    self.assertEqual(record["minimumAssetBytes"], (1 << 32) + 4096)
                    self.assertEqual(record["requiredImports"], ["metalcity_guest_file.dll!metalcity_guest_file_call"])
                    self.assertEqual(set(record["requiredCapabilities"]), {
                        "embedded-arm64", "bounded-guest-memory", "guest-ssd-file-v1",
                        "file-offsets-64", "bounded-block-cache", "guest-streaming-v1",
                    })
                else:
                    self.assertNotIn("minimumAssetBytes", record)
                    self.assertNotIn("requiredImports", record)
                self.assertEqual(record["modules"], [{
                    "name": framework_name, "bundleIdentifier": "dev.metalcity.ssdprobe." + ("large-stream" if large else "guest-ssd"),
                    "unsignedSHA256": provenance["librarySHA256"],
                }])
                self.assertFalse(any(name.endswith(("appxmanifest.xml", record["assetFile"])) for name in archive.namelist()))
            wrong_game = root / "other-game"
            wrong_game.mkdir()
            appx = (synthetic_game / "appxmanifest.xml").read_text(encoding="utf-8")
            (wrong_game / "appxmanifest.xml").write_text(appx.replace(result["game"]["id"], "MetalCity.Other"), encoding="utf-8")
            rejected = root / "rejected.ipa"
            with self.assertRaisesRegex(ValueError, "synthetic Xbox fixture identity"):
                ssd.package_guest(generic, library, manifest, rejected, large=large, game_folder=wrong_game)
            self.assertFalse(rejected.exists())
