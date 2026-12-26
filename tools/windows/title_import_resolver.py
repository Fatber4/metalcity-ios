"""Resolve PE import metadata before a module reaches the AOT runtime."""

from collections import defaultdict
from pathlib import PureWindowsPath
import re

MAX_FORWARDERS = 32
MAX_REACHABLE_MODULES = 4096
MAX_TRACED_IMPORTS = 100_000
API_SET_REVISION = 1
PROFILE_CONTRACT = "api-ms-win-core-profile-l1-1-0.dll"
PROFILE_SYMBOLS = {"QueryPerformanceCounter", "QueryPerformanceFrequency"}
CLOCKS = PROFILE_SYMBOLS | {"GetTickCount64"}
API_SET_SOURCE = "https://learn.microsoft.com/en-us/uwp/win32-and-com/win32-apis"


def canonical_module(name):
    if not re.fullmatch(r"[a-zA-Z0-9._+-]{1,255}", name) or name in (".", ".."):
        raise ValueError("Invalid module name")
    name = name.lower()
    if name.endswith((".dll", ".exe")):
        return name
    return name + ".dll"


class ImportResolver:
    def __init__(self, modules):
        self.modules = defaultdict(list)
        self.exports = {}
        for module in modules:
            path = module["path"]
            key = canonical_module(PureWindowsPath(path).name)
            self.modules[key].append(module)
            by_symbol = {}
            for export in module["exports"]:
                by_symbol[f"#{export['ordinal']}"] = export
                for name in export.get("names", [export["name"]]):
                    if name:
                        by_symbol[name] = export
            self.exports[path] = by_symbol

    def resolve(self, module, symbol):
        chain = []
        paths = []
        visited = set()

        def result(status, source, **metadata):
            return dict(status=status, source=source, chain=chain, paths=paths, **metadata)

        for _ in range(MAX_FORWARDERS + 1):
            try:
                module = canonical_module(module)
            except ValueError:
                return result("invalid module name", "input")
            key = (module, symbol)
            if key in visited:
                return result("forwarder cycle", "local export", repeated=dict(module=module, function=symbol))
            visited.add(key)
            chain.append(dict(module=module, function=symbol))
            if module.startswith(("api-ms-", "ext-ms-")):
                if module == PROFILE_CONTRACT and symbol in PROFILE_SYMBOLS:
                    return result("clock API-set candidate; Xbox mapping unverified", "public Windows API evidence",
                                  candidateHandler="kernel32.dll!" + symbol, confidence="candidate",
                                  mappingRevision=API_SET_REVISION, reference=API_SET_SOURCE)
                return result("API-set mapping unverified", "API-set contract", confidence="unknown",
                              mappingRevision=API_SET_REVISION)
            matches = self.modules.get(module, [])
            if len(matches) > 1:
                return result("ambiguous local module", "inventory", candidates=sorted(m["path"] for m in matches))
            if not matches:
                if module == "kernel32.dll" and symbol in CLOCKS:
                    return result("implemented with limitations", "verified synthetic clock bridge")
                return result("missing module", "inventory")
            target = matches[0]
            path = target["path"]
            if target["architecture"] != "x86-64":
                return result("unsupported local module architecture", "PE header", target=path)
            paths.append(path)
            export = self.exports[path].get(symbol)
            if export is None:
                return result("local export missing", "PE export table", target=path)
            if not export["forwarded"]:
                return result("local export candidate", "PE export table", target=path,
                              rva=export.get("rva"), ordinal=export["ordinal"])
            forwarded = export.get("forwarder")
            if forwarded is None:
                return result("forwarded export unverified", "legacy inventory", target=path)
            module, dot, symbol = forwarded.rpartition(".")
            if not dot or not module or not symbol or (
                symbol.startswith("#") and not re.fullmatch(r"#(?:0|[1-9][0-9]{0,4})", symbol)
            ) or (symbol.startswith("#") and int(symbol[1:]) > 65535):
                return result("invalid forwarder", "PE export table", target=path)
        return result("forwarder depth limit", "local export")
