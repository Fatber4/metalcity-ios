"""Prepare and package a private, inspection-only title framework."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import struct
import time

import aot_fixture as aot
import ios_toolchain as ios
from analyze_title import PE
import title_aot

FRAMEWORK = "MetalCityTitleInspection"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_verify_title_imports_v2",)

MS_API = "https://learn.microsoft.com/en-us/windows/win32/api/"
POSIX = "crates/baremetal-hle/src/host_posix"
BINDINGS = {
    ("vcruntime140.dll", "memcpy"): (
        "COPY", "title_copy_import", "void *(void *, const void *, size_t)",
        "https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/memcpy-wmemcpy",
        "readable source and writable nonexecutable destination in the image",
        POSIX + "/ucrt.rs::host_copy",
    ),
    ("api-ms-win-core-profile-l1-1-0.dll", "QueryPerformanceCounter"): (
        "COUNTER", "title_counter_import", "BOOL (LARGE_INTEGER *)",
        MS_API + "profileapi/nf-profileapi-queryperformancecounter", "writable 8-byte aligned LARGE_INTEGER",
        POSIX + ".rs::QueryPerformanceCounter",
    ),
    ("api-ms-win-core-sysinfo-l1-1-0.dll", "GetSystemTimeAsFileTime"): (
        "FILETIME", "title_filetime_import", "void (FILETIME *)",
        MS_API + "sysinfoapi/nf-sysinfoapi-getsystemtimeasfiletime", "writable FILETIME with 4-byte alignment",
        POSIX + "/system.rs::GetSystemTimeAsFileTime",
    ),
    ("api-ms-win-core-processthreads-l1-1-0.dll", "GetCurrentProcessId"): (
        "PROCESS_ID", "title_process_id_import", "DWORD (void)",
        MS_API + "processthreadsapi/nf-processthreadsapi-getcurrentprocessid", "no guest memory",
        POSIX + ".rs::GetCurrentProcessId",
    ),
}


def binding_for(row):
    return BINDINGS.get((row["module"].lower(), row["function"]))


def import_support(row):
    binding = binding_for(row)
    if binding:
        return "bounded memcpy adapter" if binding[0] == "COPY" else "bounded Win32 provider"
    if row["module"].lower().startswith(("api-ms-", "ext-ms-")):
        return "Xbox API-set mapping unverified"
    if row["resolution"]["status"] == "local export candidate":
        return "provider not registered with verified ABI"
    return row["resolution"]["status"]


def audit_import(row):
    binding = binding_for(row)
    reason = import_support(row)
    result = dict(row, bindingStatus=reason, provider=None, importKind="unverified",
                  callingConvention=None, signature=None, remainingBlocker=reason)
    if binding:
        kind, provider, signature, evidence, memory, upstream = binding
        result.update(provider=f"MetalCity {provider}", importKind="function", callingConvention="Win64",
                      signature=signature, signatureEvidence=evidence, guestMemory=memory, upstream=upstream,
                      runtimeState="registered image and RT_MULTI token registry",
                      aliasEvidence=None if kind == "COPY" else "public Win32 ABI and pinned upstream dispatch",
                      remainingBlocker=None)
    else:
        module, symbol = row["module"].lower(), row["function"]
        if module.startswith("api-ms-win-core-libraryloader-"):
            result.update(upstream=f"crates/baremetal-hle/src/modules/kernel.rs::{symbol}",
                          remainingBlocker="requires a guest module registry, checked names or ordinal lookup, module lifetime and last-error state")
        elif module.startswith("api-ms-win-crt-heap-"):
            result.update(upstream=f"{POSIX}/ucrt/heap.rs::{symbol}",
                          remainingBlocker="requires owned guest heap ranges, checked allocation and shared CRT lifetime and error state")
        elif module.startswith("api-ms-win-crt-runtime-"):
            result.update(upstream=f"{POSIX}/ucrt/runtime.rs",
                          remainingBlocker="requires verified CRT startup, callback table, exit handling or SEH behavior")
        elif symbol == "GetCurrentThreadId":
            result.update(upstream=f"{POSIX}.rs::GetCurrentThreadId",
                          remainingBlocker="requires stable guest thread IDs shared with the TEB and synchronization services")
        elif symbol == "InitializeSListHead":
            result.update(upstream=f"{POSIX}/system.rs::InitializeSListHead",
                          remainingBlocker="requires a compatible 16-byte aligned list layout and matching interlocked operations")
        elif symbol == "__C_specific_handler":
            result.update(upstream=f"{POSIX}.rs::exceptions",
                          remainingBlocker="requires guest SEH and unwind context")
        elif symbol == "__std_type_info_destroy_list":
            result.update(remainingBlocker="requires a compatible registered CRT provider with RTTI allocation ownership")
    return result


def image_plan(data, inventory, bindings):
    pe = PE(BytesIO(data), len(data))
    if pe.machine != 0x8664 or not 0 < pe.headers <= min(len(data), pe.image_size) <= title_aot.MAX_IMAGE:
        raise ValueError("Invalid AMD64 image or header bounds")
    if pe.image_size > title_aot.MAX_IMAGE or pe.base > (1 << 64) - 1 - pe.image_size:
        raise ValueError("Image exceeds inspection limits")
    image = bytearray(pe.image_size)
    image[:pe.headers] = data[:pe.headers]
    sections = []
    end = pe.headers
    for section in sorted(pe.sections, key=lambda section: section["rva"]):
        start, flags = section["rva"], section["flags"]
        width = max(section["rawSize"], section["virtualSize"])
        if not width:
            continue
        if start < end or start + width > len(image) or flags & 0xA0000000 == 0xA0000000:
            raise ValueError("Overlapping, out-of-range or writable executable section")
        end = start + width
        raw = section["rawOffset"]
        image[start:start + section["rawSize"]] = data[raw:raw + section["rawSize"]]
        sections.append((start, width, flags))

    def mapped(rva, width):
        return any(start <= rva and rva + width <= start + size for start, size, _ in sections)

    slots = [item["iatRVA"] for item in inventory["imports"]]
    if any(slot % 8 or not mapped(slot, 8) for slot in slots) or len(set(slots)) != len(slots):
        raise ValueError("Invalid or duplicate IAT slot")
    keys = ("module", "function", "iatRVA")
    if [tuple(row[k] for k in keys) for row in bindings] != [
        tuple(row[k] for k in keys) for row in inventory["imports"]
    ]:
        raise ValueError("Private import report disagrees with the original PE")
    rva, size = pe.directory(5)
    if not rva or not size or not mapped(rva, size):
        raise ValueError("Missing or invalid base relocation directory")
    fixups = {}
    cursor = rva
    while cursor < rva + size:
        if rva + size - cursor < 8:
            raise ValueError("Truncated base relocation block")
        page, length = struct.unpack_from("<II", image, cursor)
        if (page & 4095 or length < 8 or length % 4 or cursor + length > rva + size):
            raise ValueError("Malformed base relocation block")
        for offset in range(cursor + 8, cursor + length, 2):
            record, = struct.unpack_from("<H", image, offset)
            kind, slot = record >> 12, page + (record & 4095)
            if kind == 0:
                continue
            if kind != 10 or not mapped(slot, 8) or slot in fixups or any(abs(slot - iat) < 8 for iat in slots):
                raise ValueError("Unsupported or invalid DIR64 relocation slot")
            value, = struct.unpack_from("<Q", image, slot)
            target = value - pe.base
            if not mapped(target, 1):
                raise ValueError("DIR64 target does not belong to this image")
            fixups[slot] = target
        cursor += length
    if any(right - left < 8 for left, right in zip(sorted(fixups), sorted(fixups)[1:])):
        raise ValueError("Overlapping DIR64 slots")
    if len(fixups) != inventory["relocations"].get("10", 0) or not fixups:
        raise ValueError("DIR64 count differs from the PE inventory")
    return pe.base, image, sections, sorted(fixups.items()), slots


def prepare(pe_path, previous, output, upstream, llvm):
    prior = json.loads((previous / "report.json").read_text(encoding="utf-8"))
    if prior["schemaVersion"] != 1 or prior["upstreamRevision"] != aot.REVISION or any(
        prior["stages"][stage]["status"] != "passed" for stage in title_aot.STAGES
    ):
        raise ValueError("Expected a complete local AOT report from the pinned compiler")
    original_arm = ios.read_library(previous / "analysis.dylib")
    ios.inspect_macho(original_arm, expected_install_name=title_aot.INSTALL_NAME, required_exports=(b"_rt_unit",))
    bindings = prior["imports"]
    _, meta = title_aot.check_input(pe_path, {"sha256": prior["inputSHA256"]})
    if meta["tls"] != prior["selected"]["tls"] or meta["exceptionDirectoryBytes"] != prior["selected"]["exceptionBytes"]:
        raise ValueError("TLS or exception metadata differs from the AOT report")
    root = (aot.ROOT / "build/title-inspection").resolve()
    if not root.is_relative_to(aot.ROOT / "build") or not output.is_relative_to(root) or output == root:
        raise ValueError("Choose a fresh output subdirectory of build/title-inspection")
    output.mkdir(parents=True, exist_ok=False)
    experiment = title_aot.Experiment(output, 120)
    compiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", aot.ROOT / "build/title-aot-cargo")).resolve())
    compiler_hash = aot.digest(compiler)
    if compiler_hash != prior["compilerSHA256"]:
        raise ValueError("Compiler binary differs from the AOT report. Regenerate the local AOT report with this compiler.")
    experiment.deadline = time.monotonic() + 120
    manifest = dict(schemaVersion=1, abiVersion=2, upstreamRevision=aot.REVISION, peSHA256=prior["inputSHA256"],
                    priorArmSHA256=sha256(original_arm).hexdigest(), compilerSHA256=compiler_hash,
                    initializationEnabled=False, importsBound=0, tls=meta["tls"],
                    exceptionBytes=meta["exceptionDirectoryBytes"])

    def adapt(scratch, data, current):
        preferred, image, sections, fixups, slots = image_plan(data, current, bindings)
        counts = {str(kind): count for kind, count in current["relocations"].items()}
        if counts != prior["selected"]["relocations"] or len(slots) != prior["selected"]["importSlots"]:
            raise ValueError("Relocation or import count differs from the prior report")
        function_list = (output / "funcs.log").read_text(encoding="utf-8").splitlines()
        if function_list != (previous / "funcs.log").read_text(encoding="utf-8").splitlines():
            raise ValueError("Function discovery differs from the original AOT run")
        functions = [int(value, 16) for value in function_list]
        exports = sorted({row["rva"] for row in current["exports"] if not row["forwarded"] and
                          any(start <= row["rva"] < start + size and flags & 0x20000000
                              for start, size, flags in sections)})
        planned = [binding_for(row) for row in bindings]
        supported = sum(binding is not None for binding in planned)
        audit = [audit_import(row) for row in bindings]
        manifest["importsSupported"] = supported
        manifest.update(imageBytes=len(image), relocationCount=len(fixups), importCount=len(slots),
                        functionCount=len(functions), codeExportCount=len(exports),
                        importStatuses=dict(Counter(row["resolution"]["status"] for row in bindings)),
                        bindingStatuses=dict(Counter(row["bindingStatus"] for row in audit)),
                        adapterSHA256=aot.digest(ios.FIXTURES / "title_inspection.c"),
                        systemImportsSHA256=aot.digest(ios.FIXTURES / "title_system_imports.h"),
                        liftedSourceSHA256={path.name: aot.digest(path) for path in sorted(scratch.glob("*.c"))})
        identity = sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        manifest["identity"] = identity
        reference_base = 0x100000000 if preferred != 0x100000000 else 0x200000000
        (output / "private-inspection.json").write_text(json.dumps({
            "schemaVersion": 2,
            "identity": identity,
            "peSHA256": prior["inputSHA256"],
            "deviceBindingStatus": "not run",
            "importCounts": {
                "discovered": len(slots),
                "classified": len(audit),
                "supported": supported,
                "bound": None,
                "unresolved": len(slots) - supported,
                "unverifiedAliases": sum(row["bindingStatus"] == "Xbox API-set mapping unverified" for row in audit),
                "unverifiedSignatures": sum(row["signature"] is None for row in audit),
                "invalidSlots": 0,
                "bindingFailures": None,
            },
            "imports": audit,
            "sections": current["sections"], "exports": current["exports"],
            "preferredBase": preferred, "referenceBase": reference_base,
            "relocations": [dict(slotRVA=slot, original=preferred + target, referenceRelocated=reference_base + target)
                            for slot, target in fixups],
        }, indent=2), encoding="utf-8")

        def table(ctype, name, count_name, rows):
            return (f"static const {ctype} title_{name}[] = {{ {', '.join(rows) or '0'} }};\n"
                    f"static const unsigned title_{count_name}_count = {len(rows)};\n")

        header = (
            f'static const char title_identity[] = "{identity}";\n'
            f"static const u64 title_preferred = {preferred}ull;\n"
            "typedef struct { u32 rva, size, flags; } TitleSection;\n"
            "typedef struct { u32 slot, target; } TitleFixup;\n"
            f"static const u8 title_image[{len(image)}] = {{\n" +
            ",\n".join(f"[{i}]={byte}" for i, byte in enumerate(image) if byte) + "\n};\n"
        )
        header += table("TitleSection", "sections", "section", ["{" + ",".join(map(str, row)) + "}" for row in sections])
        header += table("TitleFixup", "fixups", "fixup", [f"{{{slot},{target}}}" for slot, target in fixups])
        header += table("u32", "import_slots", "import", list(map(str, slots)))
        kinds = ["TITLE_IMPORT_" + (binding[0] if binding else "UNSUPPORTED") for binding in planned]
        header += "#define TITLE_IMPORT_KINDS {" + (", ".join(kinds) or "TITLE_IMPORT_UNSUPPORTED") + "}\n"
        header += table("u32", "functions", "function", list(map(str, functions)))
        header += table("u32", "exports", "export", list(map(str, exports)))
        (scratch / "title_image.h").write_text(header, encoding="utf-8")
        shutil.copyfile(aot.ROOT / "SSDProbe/Sources/TitleInspectionABI.h", scratch / "TitleInspectionABI.h")
        shutil.copyfile(ios.FIXTURES / "title_system_imports.h", scratch / "title_system_imports.h")
        with (scratch / "rt_host.c").open("ab") as stream:
            stream.write(b"\n" + (ios.FIXTURES / "title_inspection.c").read_bytes())
        return dict(install_name=INSTALL_NAME, exports=EXPORTS,
                    extra_host_symbols=("_clock_gettime", "_free", "_getpid", "_memcmp", "_strcmp"))

    if not title_aot.run(experiment, pe_path, dict(path=pe_path.name, sha256=prior["inputSHA256"]),
                         compiler, upstream, llvm, None, inspection_adapter=adapt):
        raise ValueError(experiment.report["error"])
    library = ios.read_library(output / "analysis.dylib")
    ios.inspect_macho(library, expected_install_name=INSTALL_NAME, required_exports=EXPORTS, forbid_initializers=True)
    manifest.update(librarySHA256=sha256(library).hexdigest(), libraryBytes=len(library))
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def package(generic, build, output):
    if not output.is_relative_to((aot.ROOT / "build/title-inspection").resolve()):
        raise ValueError("Keep the private IPA under build/title-inspection")
    manifest = json.loads((build / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != 1 or manifest.get("abiVersion") != 2 or manifest.get("initializationEnabled") is not False:
        raise ValueError("Invalid inspection manifest")
    library = build / "analysis.dylib"
    if aot.digest(library) != manifest.get("librarySHA256"):
        raise ValueError("Unsigned framework digest differs from its manifest")
    ios.inspect_macho(ios.read_library(library), expected_install_name=INSTALL_NAME,
                      required_exports=EXPORTS, forbid_initializers=True)
    return ios.package(generic, library, output, executable_name=FRAMEWORK, bundle_suffix="title-inspection",
                       required_exports=EXPORTS, provenance=manifest,
                       required_app_marker=EXPORTS[0][1:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    builder = sub.add_parser("prepare")
    for name in ("pe", "previous", "output"):
        builder.add_argument(name, type=Path)
    builder.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    builder.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    packager = sub.add_parser("package")
    for name in ("generic", "build", "output"):
        packager.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.pe.resolve(), args.previous.resolve(), args.output.resolve(), args.upstream.resolve(), args.llvm_bin)
        else:
            print(json.dumps(package(args.generic, args.build, args.output.resolve()), indent=2))
    except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
        parser.exit(1, f"Title inspection: {error}\n")


if __name__ == "__main__":
    main()
