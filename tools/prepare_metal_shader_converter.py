#!/usr/bin/env python3
"""Stage the pinned public Apple converter headers and iOS slice for a diagnostic build."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tarfile
from urllib.request import urlopen


ARCHIVE_URL = (
    "https://github.com/intraducine/iridium/releases/download/"
    "deps-metal-shader-converter-4.0-beta2/metal-shader-converter-4.0-beta2-apple.tar.gz"
)
ARCHIVE_HASH = "f61c5bf4eadb993430642bb32c5642b1ddf2479a97b22ac307564967a4ff69d4"
DEVICE_HASH = "073f903be98e973ff38f4d79f2c48d61ef938754a77b1caedda79c9f05a068c2"
ROOT = "metal-shader-converter-4.0-beta2"
PAYLOAD = f"{ROOT}/MetalShaderConverter.pkg/Payload/usr/local"
DYLIB = "libmetalirconverter.dylib"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_macho(path):
    with path.open("rb") as stream:
        header = stream.read(32)
        magic, cpu, _, kind, count, size, _, _ = struct.unpack("<8I", header)
        if (magic, cpu, kind) != (0xfeedfacf, 0x0100000c, 6):
            raise ValueError("Expected a thin ARM64 Mach-O dylib")
        if size > 1 << 20 or count > size // 8:
            raise ValueError("Invalid Mach-O load command table")
        table = stream.read(size)
    if len(table) != size:
        raise ValueError("Truncated Mach-O load commands")
    offset = 0
    target = None
    install_name = None
    dependencies = []
    for _ in range(count):
        if offset + 8 > size:
            raise ValueError("Truncated Mach-O load command header")
        command, length = struct.unpack_from("<2I", table, offset)
        if length < 8 or offset + length > size:
            raise ValueError("Invalid Mach-O load command size")
        if command == 0x32 and length >= 24:  # LC_BUILD_VERSION
            platform, minimum, sdk = struct.unpack_from("<3I", table, offset + 8)
            target = {"platform": platform, "minimumOS": minimum, "sdk": sdk}
        if command in (0xC, 0xD, 0x80000018, 0x8000001F, 0x80000023) and length >= 24:
            name_offset = struct.unpack_from("<I", table, offset + 8)[0]
            if not 24 <= name_offset < length:
                raise ValueError("Invalid Mach-O dylib name offset")
            name = table[offset + name_offset:offset + length].split(b"\0", 1)[0].decode("ascii")
            if command == 0xD:  # LC_ID_DYLIB
                install_name = name
            else:
                dependencies.append(name)
        offset += length
    if target is None or target["platform"] != 2 or install_name != f"@rpath/{DYLIB}":
        raise ValueError("Expected the iOS device platform and the converter's @rpath install name")
    if target["minimumOS"] > 17 << 16:
        raise ValueError("The dylib requires a newer deployment target than SSDProbe")
    if any(not name.startswith(("/usr/lib/", "/System/Library/")) for name in dependencies):
        raise ValueError(f"Unexpected non-system dylib dependency: {dependencies}")
    version = lambda value: f"{value >> 16}.{value >> 8 & 255}.{value & 255}"
    return {
        "architecture": "arm64", "platform": "iOS device",
        "minimumOS": version(target["minimumOS"]), "sdk": version(target["sdk"]),
        "installName": install_name, "dependencies": dependencies,
    }


def stage(archive, output):
    if sha256(archive) != ARCHIVE_HASH:
        raise ValueError("Converter archive SHA-256 differs from the pinned release")
    with tarfile.open(archive, "r:gz") as source:
        def copy(member, destination):
            if not member.isfile():
                raise ValueError(f"Expected a regular file: {member.name}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as data, destination.open("wb") as stream:
                shutil.copyfileobj(data, stream)

        device = output / DYLIB
        copy(source.getmember(f"{PAYLOAD}/lib_iOS/{DYLIB}"), device)
        if sha256(device) != DEVICE_HASH:
            raise ValueError("Unexpected device library SHA-256")
        metadata = inspect_macho(device)
        copy(source.getmember(f"{ROOT}/Apple-License.txt"), output / "notices/Apple-License.txt")
        for namespace in ("metal_irconverter", "metal_irconverter_runtime"):
            directory = f"{PAYLOAD}/include/{namespace}/"
            for entry in source.getmembers():
                if not entry.name.startswith(directory) or not entry.isfile():
                    continue
                name = entry.name.removeprefix(directory)
                if "/" in name or "\\" in name:
                    raise ValueError(f"Unexpected nested header path: {name}")
                if name.endswith(".h"):
                    copy(entry, output / "include" / namespace / name)
                elif name in ("LICENSE.txt", "Acknowledgements.rtf"):
                    copy(entry, output / "notices" / f"{namespace}-{name}")

    version_header = (output / "include/metal_irconverter/ir_version.h").read_text(encoding="utf-8")
    sdk_version = ".".join(re.search(rf"#define IR_VERSION_{part} (\d+)", version_header)[1]
                           for part in ("MAJOR", "MINOR", "PATCH"))
    if sdk_version != "4.0.1":
        raise ValueError(f"Unexpected converter SDK version: {sdk_version}")
    (output / "device.xcconfig").write_text(
        "GCC_PREPROCESSOR_DEFINITIONS = $(inherited) METALCITY_ENABLE_MSC=1\n"
        f'HEADER_SEARCH_PATHS = $(inherited) "{output.as_posix()}/include"\n'
        f'LIBRARY_SEARCH_PATHS = "$(SRCROOT)/build/RustLibraries/$(PLATFORM_NAME)" "{output.as_posix()}"\n'
        "OTHER_LDFLAGS = $(inherited) -lbaremetal_shader -lmetalirconverter\n"
        "LD_RUNPATH_SEARCH_PATHS = $(inherited) @executable_path/Frameworks\n",
        encoding="utf-8",
    )
    metadata.update(version=sdk_version, archiveSHA256=ARCHIVE_HASH, librarySHA256=DEVICE_HASH,
                    libraryBytes=device.stat().st_size, configuration="Release-iphoneos",
                    deviceExecution="NOT RUN by build preparation")
    summary = json.dumps(metadata, indent=2) + "\n"
    (output / "converter-sdk.json").write_text(summary, encoding="utf-8")
    print(summary, end="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archive", type=Path, help="Local copy of the exact pinned release archive")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive = args.archive
    if archive is None:
        archive = output / "converter-sdk.tar.gz"
        with urlopen(ARCHIVE_URL, timeout=90) as response, archive.open("wb") as target:
            shutil.copyfileobj(response, target)
    stage(archive, output)


if __name__ == "__main__":
    main()
