#!/usr/bin/env python3
"""Inventory local PE modules without executing them."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from game_manifest import read_game_metadata

CLOCKS = {"QueryPerformanceCounter", "QueryPerformanceFrequency", "GetTickCount64"}
MAX_ITEMS = 65536


class PE:
    def __init__(self, stream, size):
        self.stream, self.size = stream, size
        if self.read(0, 2) != b"MZ":
            raise ValueError("Missing DOS signature")
        header = self.unpack("<I", 0x3c)[0]
        if self.read(header, 4) != b"PE\0\0":
            raise ValueError("Missing PE signature")
        self.machine, count, _, _, _, opt_size, _ = self.unpack("<HHIIIHH", header + 4)
        opt = header + 24
        magic = self.unpack("<H", opt)[0]
        if magic != 0x20b or opt_size < 112 or count > 96:
            raise ValueError("Unsupported optional header or section count")
        self.base = self.unpack("<Q", opt + 24)[0]
        self.image_size = self.unpack("<I", opt + 56)[0]
        self.entry = self.unpack("<I", opt + 16)[0]
        self.headers = self.unpack("<I", opt + 60)[0]
        n = self.unpack("<I", opt + 108)[0]
        if n > 16 or 112 + n * 8 > opt_size:
            raise ValueError("Invalid directory count")
        self.dirs = [self.unpack("<II", opt + 112 + i * 8) for i in range(n)]
        self.sections = []
        for i in range(count):
            raw = self.read(opt + opt_size + 40 * i, 40)
            name = raw[:8].rstrip(b"\0").decode("ascii", "replace")
            virtual, rva, length, offset = struct.unpack_from("<IIII", raw, 8)
            flags = struct.unpack_from("<I", raw, 36)[0]
            if offset + length > size:
                raise ValueError("Section exceeds file")
            self.sections.append(dict(name=name, virtualSize=virtual, rva=rva, rawSize=length,
                                      rawOffset=offset, flags=flags))

    def read(self, offset, length):
        if offset < 0 or length < 0 or length > 1024 * 1024 or offset + length > self.size:
            raise ValueError("File range out of bounds")
        self.stream.seek(offset)
        data = self.stream.read(length)
        if len(data) != length:
            raise ValueError("Short file read")
        return data

    def unpack(self, fmt, offset):
        return struct.unpack(fmt, self.read(offset, struct.calcsize(fmt)))

    def offset(self, rva, length):
        if rva < self.headers and rva + length <= self.headers:
            return rva
        for section in self.sections:
            delta = rva - section["rva"]
            if 0 <= delta and delta + length <= section["rawSize"]:
                return section["rawOffset"] + delta
        raise ValueError("Unmapped RVA")

    def at(self, fmt, rva):
        return self.unpack(fmt, self.offset(rva, struct.calcsize(fmt)))

    def string(self, rva):
        result = bytearray()
        for i in range(512):
            c = self.read(self.offset(rva + i, 1), 1)
            if c == b"\0":
                return result.decode("ascii", "replace")
            result.extend(c)
        raise ValueError("Unterminated PE string")

    def directory(self, index):
        return self.dirs[index] if index < len(self.dirs) else (0, 0)

    def inventory(self):
        imports, exports, relocations = [], [], collections.Counter()
        rva, size = self.directory(1)
        if rva:
            for i in range(min(size // 20, 4096)):
                original, stamp, chain, name, thunk = self.at("<IIIII", rva + i * 20)
                if not any((original, stamp, chain, name, thunk)):
                    break
                module = self.string(name)
                for j in range(MAX_ITEMS):
                    value = self.at("<Q", (original or thunk) + 8 * j)[0]
                    if not value:
                        break
                    symbol = "#" + str(value & 65535) if value >> 63 else self.string(value + 2)
                    imports.append(dict(module=module, function=symbol))
                    if len(imports) > MAX_ITEMS:
                        raise ValueError("Import limit exceeded")
                else:
                    raise ValueError("Unterminated import thunk")
            else:
                raise ValueError("Unterminated import directory")
        rva, size = self.directory(0)
        if rva:
            fields = self.at("<IIHHIIIIIII", rva)
            base, functions, names, targets, strings, ordinals = fields[5:]
            if max(functions, names) > MAX_ITEMS:
                raise ValueError("Export limit exceeded")
            named = {}
            for i in range(names):
                ordinal = self.at("<H", ordinals + 2 * i)[0]
                if ordinal >= functions:
                    raise ValueError("Invalid export ordinal")
                named[ordinal] = self.string(self.at("<I", strings + 4 * i)[0])
            for i in range(functions):
                target = self.at("<I", targets + 4 * i)[0]
                if target:
                    exports.append(dict(ordinal=base+i, name=named.get(i), rva=target,
                                        forwarded=rva <= target < rva + size))
        rva, size = self.directory(5)
        cursor = 0
        while rva and cursor < size:
            _, length = self.at("<II", rva + cursor)
            if length < 8 or length % 2 or cursor + length > size or size > 32*1024*1024:
                raise ValueError("Invalid relocation block")
            for pos in range(8, length, 2):
                relocations[str(self.at("<H", rva + cursor + pos)[0] >> 12)] += 1
            cursor += length
        return dict(machine=hex(self.machine), architecture="x86-64" if self.machine == 0x8664 else "unsupported",
                    imageBase=hex(self.base), imageSize=self.image_size, entryRVA=hex(self.entry),
                    sections=self.sections, imports=imports, exports=exports, relocations=dict(relocations),
                    tls=bool(self.directory(9)[0]), exceptionDirectoryBytes=self.directory(3)[1],
                    delayImportsPresent=bool(self.directory(13)[0]))


def classify(module, function, title_exports):
    if (module.casefold() == "kernel32.dll" and function in CLOCKS):
        return "implemented with limitations"
    if (module.casefold(), function) in title_exports:
        return "resolved but unverified"
    return "unknown" if function.startswith("#") else "missing"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze(root, output):
    root, output = root.resolve(), output.resolve()
    if not root.is_dir() or output == root or root in output.parents:
        raise ValueError("Use an existing input directory and an output directory outside it")
    output.mkdir(parents=True, exist_ok=False)
    modules, errors = [], []
    try:
        metadata = read_game_metadata(root)
    except (ValueError, OSError):
        metadata = {"status": "AppX metadata unavailable"}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file() or path.suffix.casefold() not in (".exe", ".dll"):
            continue
        if root not in path.resolve().parents:
            continue
        try:
            with path.open("rb") as stream:
                record = PE(stream, path.stat().st_size).inventory()
            record.update(path=str(path.relative_to(root)), sha256=digest(path))
            modules.append(record)
        except (OSError, ValueError, struct.error) as error:
            errors.append({"path": str(path.relative_to(root)), "error": str(error)})
    exports = {(Path(m["path"]).name.casefold(), e["name"]) for m in modules for e in m["exports"]
               if e["name"] and not e["forwarded"]}
    imports = []
    for m in modules:
        for item in m["imports"]:
            item["status"] = classify(item["module"], item["function"], exports)
            imports.append(dict(source=m["path"], **item))
    missing = collections.Counter((i["module"].casefold(), i["function"]) for i in imports if i["status"] == "missing")
    report = dict(analyzerVersion="1", metadata=metadata, modules=modules, errors=errors,
                  missingImports=[dict(module=k[0], function=k[1], references=v) for k,v in missing.most_common()],
                  cpuCoverage="PE metadata only; instruction decoding and lifting not evaluated",
                  shaderCoverage="No verified shader containers inspected",
                  limitations=["Dynamic imports and delay imports require further analysis",
                               "Title exports are candidates; runtime linking is unverified",
                               "Clock support covers synthetic Win32 tests only"])
    def write(name, data):
        (output / name).write_text(json.dumps(data, indent=2), encoding="utf-8")
    write("title-report.json", report)
    write("modules.json", modules)
    write("shader-summary.json", {"status": "uninspected", "reason": "No container selected"})
    with (output / "imports.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["source", "module", "function", "status"])
        writer.writeheader()
        writer.writerows(imports)
    (output / "title-report.md").write_text(
        f"# Local title analysis\n\nModules: {len(modules)}\n\nMissing imports: {len(missing)}\n\n"
        "CPU lifting and shader coverage remain unverified. Review title-report.json and imports.csv.\n",
        encoding="utf-8")
    (output / "analysis.log").write_text(f"Analyzed {len(modules)} modules; {len(errors)} errors.\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game-directory", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    analyze(args.game_directory, args.output)
