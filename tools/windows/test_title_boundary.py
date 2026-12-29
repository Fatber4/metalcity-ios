import json
from pathlib import Path
import plistlib
import stat
import tempfile
import unittest
import zipfile

import aot_fixture as aot
import ios_toolchain as ios
from test_ios_toolchain import sample_macho
import title_boundary as boundary
import title_inspection as inspection


class CombinedPackageTests(unittest.TestCase):
    def test_process_framework_requires_the_process_aware_app(self):
        for version, supported, interop, workers in ((2, inspection.STORAGE_EXPORT, False, False),
                                                     (3, inspection.WRITABLE_EXPORT, False, False),
                                                     (3, inspection.WRITABLE_EXPORT, True, False),
                                                     (3, inspection.WRITABLE_EXPORT, True, True)):
            with self.subTest(version=version, interop=interop, workers=workers):
                self.assert_process_framework_markers(version, supported, interop, workers)

    def assert_process_framework_markers(self, version, supported, interop, workers):
        directory = aot.ROOT / "build/title-inspection"
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            root = Path(temporary)
            manifest = {
                "schemaVersion": 1, "abiVersion": 2, "initializationEnabled": False,
                "startupProcessVersion": version,
                "startupInteropProbe": interop,
                "supervisedWorkerProbe": workers,
            }
            binary = root / "analysis.dylib"
            binary.write_bytes(sample_macho(install_name=inspection.INSTALL_NAME,
                                            export=inspection.EXPORTS + (supported,)))
            manifest.update(librarySHA256=aot.digest(binary), libraryBytes=binary.stat().st_size)
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            variants = [(symbol[1:],) for symbol in (inspection.PROCESS_EXPORT, inspection.STORAGE_EXPORT,
                                                     inspection.WRITABLE_EXPORT)]
            variants.append((inspection.WRITABLE_EXPORT[1:], inspection.INTEROP_APP_MARKER))
            variants.append((*variants[-1], inspection.WORKER_APP_MARKER))
            for index, markers in enumerate(variants):
                source, output = root / f"generic-{index}.ipa", root / f"result-{index}.ipa"
                with zipfile.ZipFile(source, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    app = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                    app.create_system = 3
                    app.external_attr = (stat.S_IFREG | 0o755) << 16
                    archive.writestr(app, sample_macho(library=False) + b"\0" + b"\0".join(markers))
                expected = {supported[1:]}
                if interop:
                    expected.add(inspection.INTEROP_APP_MARKER)
                if workers:
                    expected.add(inspection.WORKER_APP_MARKER)
                if not expected.issubset(markers):
                    with self.assertRaisesRegex(ValueError, "predates the requested diagnostic"):
                        inspection.package(source, root, output)
                    self.assertFalse(output.exists())
                else:
                    inspection.package(source, root, output)
                    with zipfile.ZipFile(output) as package:
                        self.assertIsNone(package.testzip())

    def test_requires_matching_app_and_embeds_both_verified_frameworks(self):
        directory = aot.ROOT / "build/title-inspection"
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            root = Path(temporary)
            pair_dir, boundary_dir = root / "pair", root / "boundary"
            for path, install, exports, fields in (
                (pair_dir, inspection.INSTALL_NAME,
                 inspection.EXPORTS + (inspection.MULTI_EXPORT, inspection.PAIR_DETAILS_EXPORT),
                 dict(schemaVersion=1, abiVersion=2, initializationEnabled=False,
                      dependency={"crossBindings": 0}, pairDetailsVersion=2, initializationPlan={"cycle": False})),
                (boundary_dir, boundary.INSTALL_NAME, boundary.EXPORTS,
                 dict(fixture=boundary.FIXTURE, abiVersion=boundary.ABI_VERSION,
                      upstreamRevision=aot.REVISION, windowsPassed=boundary.CASE_COUNT,
                      images=2, checkedStack=True)),
            ):
                path.mkdir()
                binary = path / "analysis.dylib"
                binary.write_bytes(sample_macho(install_name=install, export=exports))
                (path / "manifest.json").write_text(json.dumps(dict(
                    fields, librarySHA256=aot.digest(binary), libraryBytes=binary.stat().st_size
                )), encoding="utf-8")
            for current in (False, True):
                source, output = root / f"generic-{current}.ipa", root / f"result-{current}.ipa"
                app_bytes = sample_macho(library=False) + b"\0" + inspection.INITIALIZATION_MEMORY_MARKER
                if current:
                    app_bytes += b"\0" + boundary.APP_MARKER
                else:
                    app_bytes += b"\0MetalCity controlled DLL initialization v1"
                with zipfile.ZipFile(source, "w") as archive:
                    archive.writestr(f"{ios.APP}/Info.plist", plistlib.dumps({
                        "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                    }))
                    app = zipfile.ZipInfo(f"{ios.APP}/SSDProbe")
                    app.create_system = 3
                    app.external_attr = (stat.S_IFREG | 0o755) << 16
                    archive.writestr(app, app_bytes)
                digest = aot.digest(source)
                if current:
                    boundary.package(source, pair_dir, boundary_dir, output)
                    with zipfile.ZipFile(output) as package:
                        self.assertIsNone(package.testzip())
                        self.assertEqual(package.read(f"{ios.APP}/SSDProbe"), app_bytes)
                        for location, name in ((pair_dir, inspection.FRAMEWORK), (boundary_dir, boundary.FRAMEWORK)):
                            self.assertEqual(package.read(f"{ios.APP}/Frameworks/{name}.framework/{name}"),
                                             (location / "analysis.dylib").read_bytes())
                else:
                    with self.assertRaisesRegex(ValueError, "predates the requested diagnostic"):
                        boundary.package(source, pair_dir, boundary_dir, output)
                    self.assertFalse(output.exists())
                self.assertEqual(aot.digest(source), digest)
