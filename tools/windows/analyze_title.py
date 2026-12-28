#!/usr/bin/env python3
"""Inventory local PE modules without executing them."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path, PureWindowsPath
import struct
import subprocess

from game_manifest import read_game_metadata
from title_import_resolver import ImportResolver, MAX_REACHABLE_MODULES, MAX_TRACED_IMPORTS, canonical_module

MAX_ITEMS = 65536


class PE:
    def __init__(self, stream, size):
        self.stream, self.size = stream, size
        if self.read(0, 2) != b"MZ":
            raise ValueError("Missing DOS signature")
        header = self.unpack("<I", 0x3c)[0]
        if self.read(header, 4) != b"PE\0\0":
            raise ValueError("Missing PE signature")
        self.machine, count, _, _, _, opt_size, self.characteristics = self.unpack("<HHIIIHH", header + 4)
        opt = header + 24
        magic = self.unpack("<H", opt)[0]
        if magic != 0x20b or opt_size < 112 or count > 96:
            raise ValueError("Unsupported optional header or section count")
        self.base = self.unpack("<Q", opt + 24)[0]
        self.image_size = self.unpack("<I", opt + 56)[0]
        self.entry = self.unpack("<I", opt + 16)[0]
        self.headers = self.unpack("<I", opt + 60)[0]
        self.stack_reserve, self.stack_commit = self.unpack("<QQ", opt + 72)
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

    def string(self, rva, maximum=512):
        result = bytearray()
        for i in range(min(maximum, 512)):
            c = self.read(self.offset(rva + i, 1), 1)
            if c == b"\0":
                return result.decode("ascii", "replace")
            result.extend(c)
        raise ValueError("Unterminated PE string")

    def directory(self, index):
        return self.dirs[index] if index < len(self.dirs) else (0, 0)

    def contains_section(self, rva, size, required, forbidden=0):
        return any(
            section["rva"] <= rva and rva + size <= min(
                self.image_size, section["rva"] + max(section["rawSize"], section["virtualSize"]))
            and section["flags"] & required == required and not section["flags"] & forbidden
            for section in self.sections
        )

    def tls_plan(self):
        directory, size = self.directory(9)
        if not directory and not size:
            return None
        if not directory or size < 40 or not self.contains_section(directory, 40, 0x40000000):
            raise ValueError("Invalid PE32+ TLS directory")
        start, end, index, callbacks, zero, characteristics = self.at("<QQQQII", directory)
        if bool(start) != bool(end) or start > end:
            raise ValueError("Invalid static TLS template bounds")
        template_rva = start - self.base if start else 0
        template_bytes = end - start
        index_rva = index - self.base
        if index_rva % 4 or not self.contains_section(index_rva, 4, 0x80000000, 0x20000000):
            raise ValueError("TLS index is outside writable guest data")
        if start and not self.contains_section(template_rva, max(template_bytes, 1), 0x40000000):
            raise ValueError("Static TLS template is outside readable guest data")
        encoded_alignment = (characteristics >> 20) & 15
        if encoded_alignment == 15 or characteristics & ~(15 << 20):
            raise ValueError("Unsupported TLS alignment or characteristics")
        callback_rvas = []
        if callbacks:
            callback_rva = callbacks - self.base
            if callback_rva % 8:
                raise ValueError("Unaligned TLS callback array")
            for _ in range(256):
                if not self.contains_section(callback_rva, 8, 0x40000000, 0x20000000):
                    raise ValueError("TLS callback slot is outside readable guest data")
                pointer, = self.at("<Q", callback_rva)
                if not pointer:
                    break
                target = pointer - self.base
                if not self.contains_section(target, 1, 0x20000000, 0x80000000):
                    raise ValueError("TLS callback target is outside executable guest code")
                callback_rvas.append(target)
                callback_rva += 8
            else:
                raise ValueError("Unterminated TLS callback array")
        return dict(templateRVA=template_rva, templateBytes=template_bytes, zeroFillBytes=zero,
                    indexRVA=index_rva, alignment=(1 << (encoded_alignment - 1)) if encoded_alignment else 16,
                    callbackRVAs=callback_rvas)

    def delay_imports(self):
        directory, size = self.directory(13)
        if not directory and not size:
            return []
        if not directory or not 32 <= size <= self.image_size - directory:
            raise ValueError("Invalid delay import directory")
        imports = []
        for i in range(min(size // 32, 4096)):
            descriptor = self.at("<8I", directory + i * 32)
            if not any(descriptor):
                return imports
            flags, name, _, iat, names, _, _, _ = descriptor
            if flags != 1 or not name or not iat or not names:
                raise ValueError("Unsupported delay import VA or incomplete descriptor")
            module = self.string(name)
            for j in range(MAX_ITEMS):
                value, = self.at("<Q", names + 8 * j)
                if not value:
                    break
                if value >> 63 and value & 0x7fff_ffff_ffff_0000:
                    raise ValueError("Invalid delay ordinal import encoding")
                slot = iat + 8 * j
                self.offset(slot, 8)
                symbol = "#" + str(value & 65535) if value >> 63 else self.string(value + 2)
                imports.append(dict(module=module, function=symbol, iatRVA=slot))
                if len(imports) > MAX_ITEMS:
                    raise ValueError("Delay import limit exceeded")
            else:
                raise ValueError("Unterminated delay import thunk")
        raise ValueError("Unterminated delay import directory")

    def startup_metadata(self):
        result = dict(stackReserve=self.stack_reserve, stackCommit=self.stack_commit)
        for name, read in (("tlsPlan", self.tls_plan), ("delayImports", self.delay_imports)):
            try:
                result[name] = read()
            except ValueError as error:
                result[name + "Error"] = str(error)
        return result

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
                    if value >> 63 and value & 0x7fff_ffff_ffff_0000:
                        raise ValueError("Invalid ordinal import encoding")
                    iat_rva = thunk + 8 * j
                    self.offset(iat_rva, 8)
                    imports.append(dict(module=module, function=symbol, iatRVA=iat_rva))
                    if len(imports) > MAX_ITEMS:
                        raise ValueError("Import limit exceeded")
                else:
                    raise ValueError("Unterminated import thunk")
            else:
                raise ValueError("Unterminated import directory")
        rva, size = self.directory(0)
        if rva:
            if size < 40 or rva + size > self.image_size:
                raise ValueError("Invalid export directory range")
            fields = self.at("<IIHHIIIIIII", rva)
            base, functions, names, targets, strings, ordinals = fields[5:]
            if max(functions, names) > MAX_ITEMS:
                raise ValueError("Export limit exceeded")
            named = collections.defaultdict(list)
            seen_names = set()
            for i in range(names):
                ordinal = self.at("<H", ordinals + 2 * i)[0]
                if ordinal >= functions:
                    raise ValueError("Invalid export ordinal")
                name = self.string(self.at("<I", strings + 4 * i)[0])
                if name in seen_names:
                    raise ValueError("Duplicate export name")
                seen_names.add(name)
                named[ordinal].append(name)
            for i in range(functions):
                target = self.at("<I", targets + 4 * i)[0]
                if target:
                    aliases = named[i]
                    forwarded = rva <= target < rva + size
                    if target >= self.image_size:
                        raise ValueError("Export target outside image")
                    exports.append(dict(ordinal=base+i, name=aliases[0] if aliases else None, names=aliases,
                                        rva=target, forwarded=forwarded,
                                        forwarder=self.string(target, rva + size - target) if forwarded else None))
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
                    tls=bool(self.directory(9)[0]), exceptionDirectoryRVA=self.directory(3)[0],
                    exceptionDirectoryBytes=self.directory(3)[1],
                    delayImportsPresent=bool(self.directory(13)[0]),
                    iatDirectoryRVA=self.directory(12)[0], iatDirectoryBytes=self.directory(12)[1],
                    tlsDirectoryRVA=self.directory(9)[0], tlsDirectoryBytes=self.directory(9)[1])


def dependency_report(modules, entry_module=None):
    """Trace static DLL references through uniquely named local x86-64 modules."""
    by_path = {module["path"]: module for module in modules}
    resolver = ImportResolver(modules)

    executable_paths = [
        path for path in by_path if PureWindowsPath(path).suffix.casefold() == ".exe"
    ]
    if entry_module is not None:
        requested = PureWindowsPath(entry_module)
        matches = [path for path in executable_paths if PureWindowsPath(path) == requested]
        if len(matches) != 1:
            raise ValueError("Entry module must match one inventoried relative EXE path")
        root = matches[0]
    elif len(executable_paths) == 1:
        root = executable_paths[0]
    else:
        return {"entry": None, "entryCandidates": executable_paths,
                "status": "Select an entry EXE to trace static dependencies"}

    depths = {root: 0}
    parents = {root: None}
    pending = collections.deque([root])
    references = collections.defaultdict(set)
    resolutions = {}
    visited_imports = 0
    truncated = False
    while pending and visited_imports < MAX_TRACED_IMPORTS:
        source = pending.popleft()
        for item in by_path[source]["imports"]:
            if visited_imports >= MAX_TRACED_IMPORTS:
                truncated = True
                break
            visited_imports += 1
            key = (item["module"].casefold(), item["function"])
            if key not in resolutions:
                resolutions[key] = resolver.resolve(*key)
            resolution = resolutions[key]
            references[key].add(source)
            for target in resolution["paths"]:
                if target not in depths:
                    if len(depths) >= MAX_REACHABLE_MODULES:
                        truncated = True
                        break
                    depths[target] = depths[source] + 1
                    parents[target] = source
                    pending.append(target)
    truncated = truncated or bool(pending)

    ranked = []
    for (name, function), sources in references.items():
        ranked.append({
            "module": name, "function": function, "status": resolutions[name, function]["status"],
            "resolution": resolutions[name, function], "sources": sorted(sources),
            "minimumDepth": min(depths[source] for source in sources),
        })
    ranked.sort(key=lambda item: (
        item["minimumDepth"], -len(item["sources"]), item["module"], item["function"]
    ))
    return {
        "entry": root,
        "truncated": truncated,
        "modules": [
            {"path": path, "depth": depth, "via": parents[path],
             "tls": by_path[path]["tls"],
             "exceptionDirectoryBytes": by_path[path]["exceptionDirectoryBytes"],
             "delayImportsPresent": by_path[path]["delayImportsPresent"],
             "relocations": by_path[path]["relocations"],
             **{field: by_path[path].get(field) for field in (
                 "imageBase", "imageSize", "entryRVA", "iatDirectoryRVA", "iatDirectoryBytes",
                 "tlsDirectoryRVA", "tlsDirectoryBytes")}}
            for path, depth in depths.items()
        ],
        "imports": ranked,
        "limitations": [
            "Static regular imports only. Delay loads and dynamic imports are outside the graph.",
            "Module basename matches and local forwarder chains are static candidates. Runtime search order and binding are unverified.",
            "Depth indicates proximity to the entry module. It does not establish execution order.",
        ],
    }


def inspect_module(path, identity, *, startup_details=False):
    canonical_module(PureWindowsPath(identity).name)
    with path.open("rb") as stream:
        pe = PE(stream, path.stat().st_size)
        return dict(pe.inventory(), path=identity, **(pe.startup_metadata() if startup_details else {}))


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze(root, output, entry_module=None):
    root, output = root.resolve(), output.resolve()
    if not root.is_dir() or output == root or root in output.parents:
        raise ValueError("Use an existing input directory and an output directory outside it")
    if output.exists():
        raise ValueError("Choose a fresh output directory")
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
            record = inspect_module(path, str(path.relative_to(root)))
            record["sha256"] = digest(path)
            modules.append(record)
        except (OSError, ValueError, struct.error) as error:
            errors.append({"path": str(path.relative_to(root)), "error": str(error)})
    resolver = ImportResolver(modules)
    imports = []
    statuses = {}
    for m in modules:
        for item in m["imports"]:
            key = (item["module"].casefold(), item["function"])
            if key not in statuses:
                statuses[key] = resolver.resolve(*key)["status"]
            item["status"] = statuses[key]
            imports.append(dict(source=m["path"], **item))
    missing = collections.Counter((i["module"].casefold(), i["function"]) for i in imports if i["status"] in {"missing module", "local export missing"})
    report = dict(analyzerVersion="2", metadata=metadata, modules=modules, errors=errors,
                  missingImports=[dict(module=k[0], function=k[1], references=v) for k,v in missing.most_common()],
                  cpuCoverage="PE metadata only; instruction decoding and lifting not evaluated",
                  shaderCoverage="No verified shader containers inspected",
                  limitations=["Dynamic imports and delay imports require further analysis",
                               "Title exports are candidates; runtime linking is unverified",
                               "Clock support covers synthetic Win32 tests only"])
    trace = dependency_report(modules, entry_module)
    output.mkdir(parents=True, exist_ok=False)

    def write(name, data):
        (output / name).write_text(json.dumps(data, indent=2), encoding="utf-8")
    write("title-report.json", report)
    write("modules.json", modules)
    write("dependency-report.json", trace)
    write("shader-summary.json", {"status": "uninspected", "reason": "No container selected"})
    with (output / "imports.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["source", "module", "function", "iatRVA", "status"])
        writer.writeheader()
        # Escape spreadsheet formula prefixes in untrusted PE names and symbols.
        for item in imports:
            writer.writerow({
                key: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
                for key, value in item.items()
            })
    trace_summary = ""
    if trace["entry"] is not None:
        direct = sum(item["minimumDepth"] == 0 for item in trace["imports"])
        transitive_only = len(trace["imports"]) - direct
        trace_summary = (
            f"Reachable modules: {len(trace['modules'])}\n\n"
            f"Direct import pairs: {direct}\n\nTransitive-only pairs: {transitive_only}\n\n"
            "See dependency-report.json for ranked imports, forwarder chains and unresolved mappings.\n\n"
        )
    else:
        trace_summary = trace["status"] + ".\n\n"
    (output / "title-report.md").write_text(
        f"# Local title analysis\n\nModules: {len(modules)}\n\nMissing imports: {len(missing)}\n\n"
        + trace_summary
        + "CPU lifting and shader coverage remain unverified. Review title-report.json and imports.csv.\n",
        encoding="utf-8")
    (output / "analysis.log").write_text(f"Analyzed {len(modules)} modules; {len(errors)} errors.\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game-directory", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--entry-module", help="Relative EXE path when several are inventoried")
    args = parser.parse_args()
    try:
        analyze(args.game_directory, args.output, args.entry_module)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
