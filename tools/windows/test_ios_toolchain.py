import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import ios_toolchain as tool


def dylib_command(command, name):
    value = name.encode() + b"\0"
    value += b"\0" * ((-len(value)) % 8)
    return struct.pack("<6I", command, 24 + len(value), 24, 0, 0, 0) + value


def sample_macho(*, library=True, cpu=0x0100000C, platform=2, export=tool.EXPORT,
                 minimum=tool.MINIMUM_OS, dependency=tool.SYSTEM_LIBRARY, install_name=tool.INSTALL_NAME):
    """Create parser fixtures with realistic command layout and a single export node."""
    commands = [struct.pack("<6I", 0x32, 24, platform, minimum, minimum, 0)]
    trie = b""
    if library:
        commands.extend((dylib_command(0xD, install_name), dylib_command(0xC, dependency)))
        exports = (export,) if isinstance(export, bytes) else export
        root_size = 2 + sum(len(name) + 2 for name in exports)
        trie = bytes([0, len(exports)]) + b"".join(
            name + b"\0" + bytes([root_size + 4 * index]) for index, name in enumerate(exports)
        ) + b"\x02\x00\x01\x00" * len(exports)
        commands.append(struct.pack("<4I", 0x80000033, 16, 48 + sum(map(len, commands)), len(trie)))
    header = struct.pack("<8I", 0xFEEDFACF, cpu, 0, 6 if library else 2, len(commands),
                         sum(map(len, commands)), 0, 0)
    return header + b"".join(commands) + trie


class MachOTests(unittest.TestCase):
    def test_device_dylib(self):
        result = tool.inspect_macho(sample_macho())
        self.assertEqual(result["platform"], "iOS device")
        self.assertEqual(result["installName"], tool.INSTALL_NAME)
        self.assertEqual(result["dependencies"], [tool.SYSTEM_LIBRARY])
        self.assertFalse(result["codeSignatureCommandPresent"])

    def test_bad_library_contracts(self):
        for options, message in (
            ({"cpu": 0x01000007}, "ARM64"),
            ({"platform": 7}, "iOS device"),
            ({"platform": 1}, "iOS device"),
            ({"export": b"_different_func"}, "Missing regular export"),
            ({"minimum": 18 << 16}, "minimum OS"),
            ({"dependency": "@rpath/something.dylib"}, "required"),
            ({"install_name": "/var/other.dylib"}, "install name"),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, message):
                tool.inspect_macho(sample_macho(**options))

    def test_truncated_commands_or_exports(self):
        for data in (b"no", sample_macho()[:40], sample_macho()[:-1]):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                tool.inspect_macho(data)


class ToolchainTests(unittest.TestCase):
    def test_reports_missing_compiler_and_linker(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            with self.assertRaisesRegex(ValueError, "Missing clang"):
                tool.get_toolchain(path)
            (path / ("clang.exe" if os.name == "nt" else "clang")).touch()
            with self.assertRaisesRegex(ValueError, "Missing ld64.lld"):
                tool.get_toolchain(path)

    def test_rejects_bad_sdk_path(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "SDK root"):
                tool.sdk_inputs(Path(folder))


class IPATests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.original = self.root / "generic.ipa"
        self.output = self.root / "test.ipa"
        self.library = self.root / tool.LIBRARY
        self.data = sample_macho()
        self.library.write_bytes(self.data)

    def make_input(self, extras=(), *, app=True):
        with zipfile.ZipFile(self.original, "w") as archive:
            if app:
                archive.writestr(f"{tool.APP}/Info.plist", plistlib.dumps({
                    "CFBundleIdentifier": "dev.metalcity.ssdprobe", "CFBundleExecutable": "SSDProbe",
                }, fmt=plistlib.FMT_BINARY))
                info = zipfile.ZipInfo(f"{tool.APP}/SSDProbe")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o755) << 16
                archive.writestr(info, sample_macho(library=False))
            for name, data in extras:
                archive.writestr(name, data)

    def test_packaging_replaces_only_the_named_module(self):
        unmodified = f"{tool.APP}/Frameworks/another.dylib"
        self.make_input(((tool.EMBEDDED_LIBRARY, b"old bytes"), (unmodified, b"other bytes")))
        input_digest = hashlib.sha256(self.original.read_bytes()).digest()
        result = tool.package(self.original, self.library, self.output)
        self.assertTrue(result["replacedExistingLibrary"])
        self.assertTrue(result["signingRequired"])
        self.assertEqual(input_digest, hashlib.sha256(self.original.read_bytes()).digest())
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.read(tool.EMBEDDED_LIBRARY), self.data)
            self.assertNotIn(tool.GAME_METADATA, archive.namelist())
            self.assertEqual(plistlib.loads(archive.read(tool.FRAMEWORK_PLIST))["CFBundlePackageType"], "FMWK")
            self.assertEqual(archive.read(unmodified), b"other bytes")
            self.assertEqual(archive.getinfo(f"{tool.APP}/SSDProbe").external_attr >> 16 & 0o777, 0o755)
        with self.assertRaisesRegex(ValueError, "new output"):
            tool.package(self.original, self.library, self.output)

    def test_package_embeds_only_the_synthetic_game_metadata(self):
        self.make_input()
        folder = tool.FIXTURES / "synthetic-xbox-game"
        result = tool.package(self.original, self.library, self.output, game_folder=folder)
        expected = {"name": "MetalCity Synthetic Xbox Game", "version": "1.2.3.4", "platform": "Xbox Series X|S"}
        self.assertEqual(result["game"], expected)
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(json.loads(archive.read(tool.GAME_METADATA)), expected)
            preparation = json.loads(archive.read(f"{tool.APP}/MetalCityPreparation.json"))
            self.assertEqual(preparation["schemaVersion"], 1)
            self.assertEqual(preparation["kind"], "diagnostic")
            self.assertEqual(preparation["sha256"], result["librarySHA256"])
            self.assertEqual(archive.read(tool.EMBEDDED_LIBRARY), self.data)
            self.assertFalse(any(name.lower().endswith("appxmanifest.xml") for name in archive.namelist()))

    def test_invalid_game_manifest_leaves_no_output(self):
        self.make_input()
        manifest = self.root / "AppxManifest.XML"
        for contents, message in (
            (None, "game folder root"),
            (b"<Package", "Invalid AppXManifest"),
            (b"<!DOCTYPE Package><Package/>", "DOCTYPE"),
            (b'<Package><Identity Version="1.0"/><Properties><DisplayName>Test</DisplayName></Properties></Package>',
             "Identity Version"),
            (b'<Package><Identity Version="1.0.0.0"/><Properties><DisplayName>ms-resource:Name</DisplayName>'
             b'</Properties></Package>', "literal DisplayName"),
        ):
            if contents is not None:
                manifest.write_bytes(contents)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                tool.package(self.original, self.library, self.output, game_folder=self.root)
            self.assertFalse(self.output.exists())

    def test_package_adds_frameworks_to_generic_app(self):
        self.make_input()
        result = tool.package(self.original, self.library, self.output)
        self.assertFalse(result["replacedExistingLibrary"])
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.read(tool.EMBEDDED_LIBRARY), self.data)

    def test_invalid_archive_missing_app_and_invalid_library(self):
        self.original.write_bytes(b"invalid")
        with self.assertRaises(zipfile.BadZipFile):
            tool.package(self.original, self.library, self.output)
        self.make_input(app=False)
        with self.assertRaisesRegex(ValueError, "exactly one app"):
            tool.package(self.original, self.library, self.output)
        self.make_input()
        self.library.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "Mach-O"):
            tool.package(self.original, self.library, self.output)

    def test_unsafe_paths_and_symlinks(self):
        symlink = zipfile.ZipInfo(f"{tool.APP}/link")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extras in (
            [(f"{tool.APP}/../../unexpected", b"traversal")],
            [(f"{tool.APP}/CON.txt", b"Windows device name")],
            [(f"{tool.APP}/Text", b"file"), (f"{tool.APP}/text/child", b"child")],
            [(symlink, b"../../external")],
        ):
            with self.subTest(extras=extras):
                self.make_input(extras)
                with self.assertRaisesRegex(ValueError, "Unsafe|Case-colliding|Unsupported"):
                    tool.package(self.original, self.library, self.output)
        self.assertFalse(self.output.exists())

    def test_failed_output_validation_removes_work_directory(self):
        self.make_input()
        with patch.object(zipfile.ZipFile, "testzip", return_value="bad/output"):
            with self.assertRaisesRegex(ValueError, "CRC validation"):
                tool.package(self.original, self.library, self.output)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".metalcity-ipa-*")), [])


if __name__ == "__main__":
    unittest.main()
