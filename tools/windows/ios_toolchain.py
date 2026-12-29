#!/usr/bin/env python3
"""Build and package the synthetic, pre-signing MetalCity iOS module."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile

from game_manifest import read_game_metadata


FIXTURES = Path(__file__).with_name("fixtures")
APP = "Payload/SSDProbe.app"
LIBRARY = "metalcity_test.dylib"
FRAMEWORK = "MetalCityTest.framework"
FRAMEWORK_APP_PATH = f"{APP}/Frameworks/{FRAMEWORK}"
EMBEDDED_LIBRARY = f"{FRAMEWORK_APP_PATH}/MetalCityTest"
FRAMEWORK_PLIST = f"{FRAMEWORK_APP_PATH}/Info.plist"
GAME_METADATA = f"{APP}/MetalCityGameMetadata.json"
PREPARATION = f"{APP}/MetalCityPreparation.json"
INSTALL_NAME = f"@rpath/{FRAMEWORK}/MetalCityTest"
SYSTEM_LIBRARY = "/usr/lib/libSystem.B.dylib"
EXPORT = b"_metalcity_test_add"
MINIMUM_OS = 17 << 16
TARGET = "arm64-apple-ios17.0"
MAX_LIBRARY = 4 * 1024 * 1024
MAX_IPA_CONTENT = 2 * 1024 * 1024 * 1024


def version_string(value):
    return f"{value >> 16}.{value >> 8 & 255}.{value & 255}"


def read_uleb(data, offset, end):
    value = 0
    for shift in range(0, 64, 7):
        if offset >= end:
            break
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128 and value < 1 << 64:
            return value, offset
    raise ValueError("Malformed Mach-O export trie ULEB128")


def has_regular_export(trie, name):
    """Follow the exact export name. Re-exports and resolver stubs are excluded."""
    offset = 0
    while True:
        size, cursor = read_uleb(trie, offset, len(trie))
        end = cursor + size
        if end >= len(trie):
            raise ValueError("Truncated Mach-O export trie")
        if not name:
            if not size:
                return False
            flags, cursor = read_uleb(trie, cursor, end)
            address, cursor = read_uleb(trie, cursor, end)
            return flags == 0 and address > 0 and cursor == end
        cursor = end + 1
        for _ in range(trie[end]):
            edge_end = trie.find(b"\0", cursor)
            if edge_end <= cursor:
                raise ValueError("Malformed Mach-O export edge")
            edge = trie[cursor:edge_end]
            child, cursor = read_uleb(trie, edge_end + 1, len(trie))
            if child <= 0 or child >= len(trie):
                raise ValueError("Invalid Mach-O export node offset")
            if name.startswith(edge):
                name = name[len(edge):]
                offset = child
                break
        else:
            return False


def inspect_macho(data, *, library=True, expected_install_name=INSTALL_NAME, required_exports=(EXPORT,),
                  forbid_initializers=False, expected_dependencies=(SYSTEM_LIBRARY,)):
    if len(data) < 32:
        raise ValueError("Truncated Mach-O header")
    magic, cpu, subtype, kind, count, size, _, _ = struct.unpack_from("<8I", data)
    if magic != 0xFEEDFACF or cpu != 0x0100000C or subtype & 0xFFFFFF not in (0, 1):
        raise ValueError("Expected thin little-endian ARM64 Mach-O")
    if kind != (6 if library else 2):
        raise ValueError("Wrong Mach-O file type")
    end = 32 + size
    if end > len(data) or count > size // 8:
        raise ValueError("Invalid Mach-O load command table")
    offset = 32
    target = install_name = export = legacy_export = None
    dependencies = []
    signed = False
    for _ in range(count):
        if offset + 8 > end:
            raise ValueError("Truncated Mach-O load command")
        cmd, length = struct.unpack_from("<2I", data, offset)
        if length < 8 or length % 8 or offset + length > end:
            raise ValueError("Invalid Mach-O load command length")
        if forbid_initializers:
            if cmd in (0x11, 0x1A):
                raise ValueError("Unexpected Mach-O initialization routine")
            if cmd == 0x19:
                if length < 72 or length != 72 + 80 * struct.unpack_from("<I", data, offset + 64)[0]:
                    raise ValueError("Invalid Mach-O segment section table")
                for section in range(offset + 72, offset + length, 80):
                    flags = struct.unpack_from("<I", data, section + 64)[0]
                    if flags & 0xFF in (0x9, 0xA, 0x16):
                        raise ValueError("Unexpected Mach-O initializer or terminator section")
        if cmd == 0x32:
            if length < 24 or target is not None:
                raise ValueError("Invalid or duplicate Mach-O build version")
            target = struct.unpack_from("<3I", data, offset + 8)
        if cmd in (0xD, 0xC, 0x80000018, 0x8000001F, 0x80000023, 0x20):
            if length < 24:
                raise ValueError("Truncated Mach-O dylib command")
            name_offset, = struct.unpack_from("<I", data, offset + 8)
            name_end = data.find(b"\0", offset + name_offset, offset + length)
            if not 24 <= name_offset < length or name_end < 0:
                raise ValueError("Invalid Mach-O dylib name")
            name = data[offset + name_offset:name_end].decode("ascii")
            if cmd == 0xD:
                if install_name is not None:
                    raise ValueError("Duplicate Mach-O install name")
                install_name = name
            else:
                dependencies.append((cmd, name))
        if cmd == 0x80000033 and length == 16:
            export = struct.unpack_from("<2I", data, offset + 8)
        if cmd in (0x22, 0x80000022) and length == 48:
            legacy_export = struct.unpack_from("<2I", data, offset + 40)
        if cmd == 0x1D:
            if length != 16:
                raise ValueError("Invalid Mach-O code signature command")
            start, length_signed = struct.unpack_from("<2I", data, offset + 8)
            if start < end or not length_signed or start + length_signed > len(data):
                raise ValueError("Out-of-range Mach-O code signature")
            signed = True
        offset += length
    if offset != end or not target or target[0] != 2 or not target[1] or target[2] < target[1]:
        raise ValueError("Expected iOS device LC_BUILD_VERSION metadata")
    if library:
        if target[1] != MINIMUM_OS or install_name != expected_install_name:
            raise ValueError(f"Expected iOS 17.0.0 minimum OS and install name {expected_install_name}")
        if sorted(dependencies) != sorted((0xC, name) for name in expected_dependencies):
            raise ValueError(f"Expected only the required Mach-O dependencies {expected_dependencies}")
        start, length = export or legacy_export or (0, 0)
        if start < end or not length or start + length > len(data):
            raise ValueError("Missing or invalid Mach-O export trie")
        for symbol in required_exports:
            if not has_regular_export(data[start:start + length], symbol):
                raise ValueError(f"Missing regular export {symbol.decode()}")
    return {
        "architecture": "arm64", "platform": "iOS device",
        "minimumOS": version_string(target[1]), "linkedSDKVersion": version_string(target[2]),
        "installName": install_name, "dependencies": [name for _, name in dependencies],
        "codeSignatureCommandPresent": signed,
    }


def read_library(path, maximum=MAX_LIBRARY):
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError(f"Diagnostic library exceeds the {maximum // (1024 * 1024)} MiB limit")
    return data


def run_tool(command):
    result = subprocess.run(
        [os.fspath(arg) for arg in command], capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise ValueError(f"{Path(command[0]).name} failed ({result.returncode}):\n{result.stderr}\n{result.stdout}")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.stdout.strip()


def find_tool(name, directory):
    filename = name + (".exe" if os.name == "nt" else "")
    candidate = directory / filename if directory else shutil.which(filename)
    if not candidate or not Path(candidate).is_file():
        raise ValueError(f"Missing {filename}. Install Windows LLVM 19+ and set -LlvmBin to its bin directory.")
    return Path(candidate)


def get_toolchain(directory):
    clang, linker, objdump = (find_tool(name, directory) for name in ("clang", "ld64.lld", "llvm-objdump"))
    versions = {name: " ".join(run_tool([tool, "--version"]).splitlines()[:2])
                for name, tool in (("clang", clang), ("lld", linker), ("llvmObjdump", objdump))}
    for name in ("clang", "lld"):
        match = re.search(r"\b(?:clang version|LLD)\s+(\d+)\.", versions[name])
        if not match or int(match[1]) < 19:
            raise ValueError(f"Expected {name} 19 or newer, found {versions[name]}")
    return clang, linker, objdump, versions


def sdk_inputs(root):
    if root is None:
        return "17.0", [FIXTURES / "libSystem-test-interface.tbd"], "synthetic-interface"
    settings = root / "SDKSettings.json"
    if not settings.is_file() or not (root / "usr/lib/libSystem.tbd").is_file():
        raise ValueError("SDK root must contain SDKSettings.json and usr/lib/libSystem.tbd")
    info = json.loads(settings.read_text(encoding="utf-8"))
    version = info.get("Version")
    if not str(info.get("CanonicalName", "")).startswith("iphoneos") or not isinstance(version, str):
        raise ValueError("Use an iPhoneOS SDK directory, not an iPhoneSimulator or macOS SDK")
    if not re.fullmatch(r"\d{1,4}\.\d{1,2}(?:\.\d{1,2})?", version) or int(version.split(".")[0]) < 17:
        raise ValueError("Expected an iPhoneOS SDK version of 17.0 or newer")
    return version, ["-syslibroot", root, "-lSystem"], "iPhoneOS SDK"


def build(output, llvm_bin=None, sdk_root=None):
    clang, linker, objdump, versions = get_toolchain(llvm_bin)
    sdk_version, sdk_flags, sdk_source = sdk_inputs(sdk_root)
    source = FIXTURES / "test_library.c"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="metalcity-build-", dir=output) as temp:
        scratch = Path(temp)
        obj, dylib = scratch / "test_library.o", scratch / LIBRARY
        run_tool([clang, f"--target={TARGET}", "-std=c11", "-O2", "-ffreestanding", "-fvisibility=hidden",
                  "-fno-stack-protector", "-Wall", "-Wextra", "-Werror", "-c", source.resolve(), "-o", obj])
        run_tool([linker, "-dylib", "-arch", "arm64", "-platform_version", "ios", "17.0", sdk_version,
                  "-install_name", INSTALL_NAME, "-exported_symbol", EXPORT.decode(), "-undefined", "error",
                  "-no_adhoc_codesign", "-o", dylib, obj, *sdk_flags])
        data = read_library(dylib)
        metadata = inspect_macho(data)
        inspection = run_tool([objdump, "--macho", "--private-headers", "--exports-trie", dylib])
        if EXPORT.decode() not in inspection:
            raise ValueError("llvm-objdump did not report the expected Mach-O export")
        manifest = {
            "host": sys.platform, "tools": versions, "targetTriple": TARGET, "sdkSource": sdk_source,
            "appleSDKVersion": sdk_version if sdk_root else None, "sourceSHA256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "librarySHA256": hashlib.sha256(data).hexdigest(), "libraryBytes": len(data),
            "export": EXPORT.decode(), "signing": "Unsigned. Sign nested code and then the app before installation.",
            **metadata,
        }
        (scratch / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (scratch / "macho-inspection.txt").write_text(inspection + "\n", encoding="utf-8")
        for name in (LIBRARY, "macho-inspection.txt", "build-manifest.json"):
            (scratch / name).replace(output / name)
    print(json.dumps(manifest, indent=2))


def zip_entries(archive):
    entries = {}
    names = {}
    total = 0
    info_list = archive.infolist()
    if len(info_list) > 50_000:
        raise ValueError("Too many IPA entries")
    for info in info_list:
        name = info.filename.rstrip("/") if info.is_dir() else info.filename
        parts = name.split("/")
        if info.orig_filename != info.filename or any(
            not part or part in (".", "..") or part.endswith((".", " "))
            or any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)
            or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", part.split(".")[0])
            for part in parts
        ):
            raise ValueError(f"Unsafe IPA path: {info.orig_filename!r}")
        mode = stat.S_IFMT(info.external_attr >> 16)
        if info.flag_bits & 1 or mode not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
            raise ValueError(f"Unsupported IPA entry: {name}")
        if name in entries:
            raise ValueError(f"Duplicate IPA entry: {name}")
        for depth in range(1, len(parts) + 1):
            prefix = "/".join(parts[:depth])
            if names.setdefault(prefix.casefold(), prefix) != prefix:
                raise ValueError(f"Case-colliding IPA paths: {prefix}")
        total += info.file_size
        if total > MAX_IPA_CONTENT:
            raise ValueError("IPA exceeds the uncompressed size limit")
        entries[name] = info
    for name in entries:
        pieces = name.split("/")
        for depth in range(1, len(pieces)):
            parent = entries.get("/".join(pieces[:depth]))
            if parent and not parent.is_dir():
                raise ValueError(f"File used as IPA directory: {parent.filename}")
    return entries


def read_entry(archive, entries, name, maximum):
    info = entries.get(name)
    if info is None or info.is_dir() or info.file_size > maximum:
        raise ValueError(f"Missing or invalid IPA entry: {name}")
    with archive.open(info) as stream:
        return stream.read()


def validate_app(archive, entries):
    nested_apps = {name.split("/")[1] for name in entries if name.startswith("Payload/")
                   and name.split("/")[1].casefold().endswith(".app")}
    if nested_apps != {"SSDProbe.app"}:
        raise ValueError("Expected exactly one app at Payload/SSDProbe.app")
    info = plistlib.loads(read_entry(archive, entries, f"{APP}/Info.plist", 1024 * 1024))
    if (not isinstance(info, dict) or info.get("CFBundleIdentifier") != "dev.metalcity.ssdprobe"
            or info.get("CFBundleExecutable") != "SSDProbe"):
        raise ValueError("Input IPA is not the generic MetalCity build")
    if any(name == f"{APP}/embedded.mobileprovision" or name == f"{APP}/_CodeSignature"
           or name.startswith(f"{APP}/_CodeSignature/") for name in entries):
        raise ValueError("Use the unsigned generic IPA before signing")
    executable = read_entry(archive, entries, f"{APP}/SSDProbe", 128 * 1024 * 1024)
    inspect_macho(executable, library=False)
    return executable


def package(generic, library, output, *, executable_name="MetalCityTest", bundle_suffix="toolchain",
            required_exports=(EXPORT,), provenance=None, required_app_marker=None, game_folder=None,
            prepared_runtime=None, maximum_library=MAX_LIBRARY):
    if output.resolve() in (generic.resolve(), library.resolve()) or output.exists():
        raise ValueError("Select a new output path. Input files and existing output are preserved")
    if not output.parent.is_dir():
        raise ValueError("Create the output directory before packaging")
    game = read_game_metadata(game_folder, include_identity=prepared_runtime is not None) if game_folder is not None else None
    if prepared_runtime is not None and (game is None or game["id"] != prepared_runtime["gameID"]):
        raise ValueError("Prepared launch accepts only the project synthetic Xbox fixture identity")
    data = read_library(library, maximum_library)
    framework_path = f"{APP}/Frameworks/{executable_name}.framework"
    embedded_library = f"{framework_path}/{executable_name}"
    metadata = inspect_macho(data, expected_install_name=f"@rpath/{executable_name}.framework/{executable_name}",
                             required_exports=required_exports)
    digest = hashlib.sha256(data).hexdigest()
    framework_info = plistlib.dumps({
        "CFBundleIdentifier": f"dev.metalcity.ssdprobe.{bundle_suffix}",
        "CFBundleExecutable": executable_name, "CFBundleName": executable_name,
        "CFBundlePackageType": "FMWK", "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1",
        "CFBundleSupportedPlatforms": ["iPhoneOS"], "MinimumOSVersion": "17.0",
    })
    additions = {embedded_library: data, f"{framework_path}/Info.plist": framework_info}
    if game is not None:
        additions[GAME_METADATA] = json.dumps(game, ensure_ascii=False).encode("utf-8") + b"\n"
        preparation = {
            "schemaVersion": 1,
            "kind": "diagnostic",
            "framework": executable_name,
            "sha256": digest,
        }
        if prepared_runtime is not None:
            preparation = {
                **prepared_runtime, "game": game,
                "modules": [{"name": executable_name, "bundleIdentifier": f"dev.metalcity.ssdprobe.{bundle_suffix}",
                             "unsignedSHA256": digest}],
            }
        additions[PREPARATION] = json.dumps(preparation, ensure_ascii=False).encode("utf-8") + b"\n"
    if provenance is not None:
        if provenance.get("librarySHA256") != digest or provenance.get("libraryBytes") != len(data):
            raise ValueError("AOT manifest does not describe the supplied unsigned framework")
        additions[f"{framework_path}/AOTManifest.json"] = json.dumps(provenance, indent=2).encode() + b"\n"
    replaced = False
    with tempfile.TemporaryDirectory(prefix=".metalcity-ipa-", dir=output.parent) as temp:
        scratch = Path(temp)
        extracted = scratch / "extracted"
        pending = scratch / "pending.ipa"
        with zipfile.ZipFile(generic) as original:
            entries = zip_entries(original)
            executable = validate_app(original, entries)
            markers = ((required_app_marker,) if isinstance(required_app_marker, bytes)
                       else required_app_marker or ())
            if any(marker not in executable for marker in markers):
                raise ValueError("This generic IPA predates the requested diagnostic. Use the IPA from the matching workflow run.")
            reserved = {path.casefold(): path for path in [*additions, framework_path, f"{APP}/Frameworks"]}
            for name, info in entries.items():
                if reserved.get(name.casefold(), name) != name:
                    raise ValueError(f"Case-colliding IPA path: {name}")
                if name.startswith(f"{framework_path}/_CodeSignature"):
                    raise ValueError("The test framework must be unsigned before replacement")
                if name in additions:
                    if info.is_dir():
                        raise ValueError(f"IPA file is a directory: {name}")
                    if name == embedded_library:
                        replaced = True
                    continue
                destination = extracted / name
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with original.open(info) as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target)
            for name, content in additions.items():
                destination = extracted / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
            with zipfile.ZipFile(pending, "w", compression=zipfile.ZIP_DEFLATED) as result:
                result.comment = original.comment
                for name, info in entries.items():
                    if name in additions:
                        continue
                    if info.is_dir():
                        result.writestr(info, b"")
                    else:
                        with (extracted / name).open("rb") as source, result.open(info, "w") as target:
                            shutil.copyfileobj(source, target)
                for name in additions:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    permissions = 0o755 if name == embedded_library else 0o644
                    info.external_attr = (stat.S_IFREG | permissions) << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    result.writestr(info, (extracted / name).read_bytes())
        with zipfile.ZipFile(pending) as result:
            output_entries = zip_entries(result)
            if validate_app(result, output_entries) != executable or result.testzip():
                raise ValueError("Repacked IPA failed executable or CRC validation")
            for name, content in additions.items():
                if read_entry(result, output_entries, name, maximum_library) != content:
                    raise ValueError(f"Repacked IPA contains unexpected bytes at {name}")
        pending.rename(output)
    return {
        "output": str(output), "embedded": embedded_library, "replacedExistingLibrary": replaced,
        "librarySHA256": digest, "signingRequired": True, **metadata,
        **({"game": game} if game is not None else {}),
        **({"preparation": preparation} if prepared_runtime is not None else {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--llvm-bin", type=Path)
    build_parser.add_argument("--sdk-root", type=Path)
    build_parser.add_argument("--output-dir", type=Path, required=True)
    package_parser = commands.add_parser("package")
    for argument in ("generic", "library", "output"):
        package_parser.add_argument(argument, type=Path)
    package_parser.add_argument("--game-folder", type=Path, help="Loose Xbox Series game folder with AppXManifest.xml")
    inspect_parser = commands.add_parser("inspect")
    inspect_parser.add_argument("library", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output_dir.resolve(), args.llvm_bin, args.sdk_root)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.library, args.output, game_folder=args.game_folder), indent=2))
        else:
            print(json.dumps(inspect_macho(read_library(args.library)), indent=2))
    except (ValueError, OSError, zipfile.BadZipFile, plistlib.InvalidFileException, RuntimeError) as error:
        parser.exit(1, f"MetalCity toolchain: {error}\n")


if __name__ == "__main__":
    main()
