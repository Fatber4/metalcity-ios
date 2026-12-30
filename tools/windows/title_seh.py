"""Build the project-owned exception differential fixture and lift it."""

import ctypes
import re
import shutil
import subprocess
import sys

import ios_toolchain as ios
from analyze_title import inspect_module
from title_checked_runtime import build_runtime_archive


IMPORTS = {
    "api-ms-win-core-errorhandling-l1-1-0.dll": ("RaiseException",),
    "api-ms-win-core-rtlsupport-l1-1-0.dll": ("RtlUnwind", "RtlUnwindEx"),
    "api-ms-win-crt-heap-l1-1-0.dll": ("malloc", "free"),
    "api-ms-win-crt-runtime-l1-1-0.dll": ("_crt_atexit", "_cexit", "_beginthreadex", "_endthreadex", "_wassert",
                                        "_crt_at_quick_exit", "quick_exit"),
    "api-ms-win-core-fibers-l1-1-0.dll": ("FlsAlloc",),
    "api-ms-win-core-synch-l1-1-0.dll": ("InitializeCriticalSectionEx", "EnterCriticalSection"),
    "api-ms-win-core-processthreads-l1-1-0.dll": ("TerminateProcess", "CreateThread"),
    "kernel32.dll": ("ResumeThread", "WaitForSingleObject", "GetExitCodeThread", "CloseHandle"),
}


def windows_reference(path):
    library = ctypes.WinDLL(str(path))
    run = library.seh_guest
    run.argtypes, run.restype = [ctypes.c_uint32], ctypes.c_uint32
    for mode, expected in ((0, 41), (1, 78), (2, 89), (6, 41), (0, 41)):
        observed = run(mode)
        if observed != expected:
            raise ValueError(f"Native Windows exception case {mode}: {observed}, expected {expected}")
    memory = library.memory_guest
    memory.argtypes, memory.restype = [ctypes.c_uint64, ctypes.c_void_p], ctypes.c_uint32
    header = ctypes.c_uint16(0x5a4d)
    if memory(0, ctypes.byref(header)) != 41:
        raise ValueError("Native Windows memory fixture returned an unexpected value")
    print("Native Windows exception reference passed 5/5. Valid memory case passed.")


def build_fixture(experiment, compiler, scratch, llvm):
    folder = scratch / "seh"
    folder.mkdir()
    clang, linker = (ios.find_tool(name, llvm) for name in ("clang", "lld-link"))
    libraries = []
    for module, names in IMPORTS.items():
        definition, library = folder / (module + ".def"), folder / (module + ".lib")
        definition.write_text(f"LIBRARY {module}\nEXPORTS\n" + "\n".join(names) + "\n", encoding="ascii")
        ios.run_tool([linker, "/lib", "/machine:x64", f"/def:{definition}", f"/out:{library}"])
        libraries.append(library)
    obj, pe = folder / "guest.obj", folder / "exception-fixture.dll"
    ios.run_tool([clang, "--target=x86_64-pc-windows-msvc", "-c",
                  ios.FIXTURES / "title_seh_guest.s", "-o", obj])
    ios.run_tool([linker, "/dll", "/noentry", "/nodefaultlib", "/timestamp:0", "/export:seh_guest", "/export:memory_guest",
                  "/export:tls_probe", "/export:tls_fixture_callback", "/export:thread_loop",
                  "/export:thread_create_guest", "/export:thread_exit_guest",
                  "/export:thread_fls_destructor", "/export:crt_assert_guest",
                  "/export:thread_handle_guest", "/export:thread_notice_dllmain",
                  "/export:crt_quick_guest",
                  f"/out:{pe}", obj, *libraries])
    # A separate process contains a failed native exception test.
    experiment.command("lift", "native-seh-reference", [sys.executable, __file__, pe])
    meta = inspect_module(pe, pe.name)
    discovered = experiment.command("lift", "seh-functions", [compiler, "funcs", pe])
    functions = [int(line, 16) for line in discovered.read_text(encoding="utf-8").splitlines()]
    lifted = experiment.command("lift", "seh-lift", [compiler, "lift-split", pe, folder, "64"])
    units = sorted(folder.glob("tu_*.c"))
    report = lifted.read_text(encoding="utf-8")
    if not units or not re.search(rf"\b{len(functions)} functions, {len(functions)} lifted, 0 stubbed\b", report):
        raise ValueError("Synthetic exception fixture has an incomplete lift")
    return pe.read_bytes(), meta, functions, [*units, folder / "table.c", folder / "rt_unit.c"]


def prepare_resume_points(sources, table, image_base):
    """Keep only pad entries emitted in the owning lifted function's resume switch."""
    declared = set(re.findall(r"^void pad_([0-9a-f]+)_([0-9a-f]+)\(Cpu \*c\);$",
                              table.read_text(encoding="utf-8"), re.MULTILINE))
    points = []
    for path in sources:
        body = path.read_text(encoding="utf-8")
        for owner, cases in re.findall(
            r"static void fb_([0-9a-f]+)\(Cpu \*c, int resume\).*?"
            r"if \(resume\) switch \(rt_resume_va - \(u64\)IMG \+ IMAGE_BASE\) \{"
            r"(.*?)default: rt_trap", body, re.DOTALL,
        ):
            for case in re.findall(r"\bcase (0x[0-9a-f]+)(?:ull)?:", cases):
                pad = int(case, 16) - image_base
                if (owner, f"{pad:x}") in declared:
                    points.append((int(owner, 16), pad))
        def annotate(match):
            return f"{match[0]} fr.title_owner = (u64)IMG + 0x{match[1]}ull;"
        body = re.sub(r"void f_([0-9a-f]+)\(Cpu \*c\) \{ RtFrame fr; rt_frame_enter\(&fr, c\);",
                      annotate, body)
        path.write_text(body, encoding="utf-8")
    return sorted(set(points))


def windows_lifted(experiment, scratch, upstream, llvm, sources, instrumented, identity, dependency, attach,
                   group=None, process_root=None, trace_modules=()):
    """Run the same C adapter and lifted fixture with Windows platform shims."""
    clang, linker = (ios.find_tool(name, llvm) for name in ("clang", "lld-link"))
    host = scratch / "rt_host.c"
    original = host.read_text(encoding="utf-8")
    adapter_start = original.index("#define TITLE_CHECKED_RUNTIME")
    body = original[:adapter_start]
    signal_start = body.index("static RtFaultHook fault_hook;")
    body = body[:signal_start]
    for header in ("pthread.h", "sys/mman.h", "signal.h", "dlfcn.h", "sys/ucontext.h"):
        body = body.replace(f"#include <{header}>\n", "")
    body = body.replace('#include "rt.h"', '#include "rt.h"\n#include "title_seh_windows_host.h"')
    body += 'void rt_de(Cpu *cpu, u64 ip, int overflow) { (void)cpu; (void)ip; (void)overflow; rt_trap("#DE"); }\n'
    windows_host = scratch / "windows_seh_host.c"
    windows_host.write_text(body + original[adapter_start:], encoding="utf-8")
    shutil.copyfile(ios.FIXTURES / "title_seh_windows_host.h", scratch / "title_seh_windows_host.h")
    library = build_runtime_archive(experiment, scratch, upstream, windows=True)
    objects = []
    for source in [*sources, windows_host]:
        target = source.with_suffix(".obj")
        flags = ["-DRT_MULTI"] if source == windows_host else []
        if source in instrumented:
            flags.extend(("-fsanitize-coverage=trace-pc,bb,no-prune", "-fno-sanitize-link-runtime"))
            # The pinned lifter emits an ARM hint for AMD64 PAUSE. Preserve
            # the equivalent hint in the Windows oracle's private copy.
            lifted = source.read_text(encoding="utf-8")
            hint = '__asm__ volatile("yield" ::: "memory");'
            if hint in lifted:
                oracle_source = source.with_suffix(".windows.c")
                oracle_source.write_text(lifted.replace(hint, hint.replace('"yield"', '"pause"')), encoding="utf-8")
                source = oracle_source
        experiment.command("compile", f"win-seh-{source.stem}", [
            clang, "--target=x86_64-pc-windows-msvc", "-O2", "-ffp-contract=off", "-DRT_TSO",
            *flags, "-c", source, "-o", target,
        ])
        objects.append(target)
    dll = scratch / "lifted-exception-oracle.dll"
    export = "metalcity_verify_title_dependency_v2" if dependency else "metalcity_verify_title_imports_v2"
    attach_export = ["/export:metalcity_attempt_title_attach_v1"] if attach else []
    group_symbol = "metalcity_attempt_title_process_v3" if process_root is not None else "metalcity_attempt_title_group_v1"
    if group:
        attach_export.append(f"/export:{group_symbol}")
    if trace_modules:
        attach_export.append("/export:metalcity_trace_title_attach_v1")
    experiment.command("link", "win-seh-link", [
        linker, "/dll", "/noentry", "/nodefaultlib:clang_rt.ubsan_standalone.lib",
        f"/export:{export}", *attach_export, f"/out:{dll}", *objects, library, "kernel32.lib", "msvcrt.lib",
        "vcruntime.lib", "ucrt.lib",
    ])
    experiment.command("inspect", "lifted-seh-reference", [sys.executable, __file__, dll, identity, export])
    if attach:
        experiment.command("inspect", "windows-real-attach", [
            sys.executable, __file__, dll, identity, "metalcity_attempt_title_attach_v1",
        ])
    if group:
        arguments = [row["name"] for row in group]
        if process_root is not None:
            main = group[-1]
            arguments = [process_root / main["path"], main["inputSHA256"],
                         experiment.output / "startup-import-coverage.json"]
        experiment.command("inspect", "windows-shared-startup", [
            sys.executable, __file__, dll, identity, group_symbol, *arguments,
        ])
        for index, name in enumerate(trace_modules, 1):
            experiment.command("inspect", f"windows-dll-trace-{index}", [
                sys.executable, __file__, dll, identity, "metalcity_trace_title_attach_v1", *arguments, name,
            ])


def windows_lifted_reference(path, identity, export, *module_names):
    if export == "metalcity_attempt_title_group_v1":
        from title_group_reference import run_group
        run_group(path, identity, module_names)
        return
    if export in {"metalcity_attempt_title_process_v3", "metalcity_trace_title_attach_v1"}:
        import json
        from pathlib import Path

        from title_group_reference import run_process
        plan = json.loads(Path(module_names[2]).read_text(encoding="utf-8"))
        trace = module_names[3] if export == "metalcity_trace_title_attach_v1" else None
        run_process(path, identity, *module_names[:2], plan, trace=trace)
        return
    if export == "metalcity_attempt_title_attach_v1":
        windows_attach_reference(path, identity)
        return
    run = getattr(ctypes.WinDLL(str(path)), export)
    run.argtypes = [ctypes.c_char_p] + [ctypes.c_void_p] * (3 if export.endswith("dependency_v2") else 1)
    run.restype = ctypes.c_int32
    for _ in range(2):
        outputs = [(ctypes.c_uint64 * 32)() for _ in run.argtypes[1:]]
        status = run(identity.encode("ascii"), *outputs)
        if status:
            raise ValueError(f"Windows lifted exception diagnostic failed with inspection status {status}")
    print("Lifted Windows exception 11/11, memory/rollback 9/9, static TLS isolation and supervised workers passed twice.")


def windows_attach_reference(path, identity):
    class Stage(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in (
            "elapsedNs", "memoryChecks", "faultAddress", "faultWidth",
        )] + [(name, ctypes.c_uint32) for name in (
            "entryRVA", "outcome", "status", "checkpoints", "imports", "faultAccess", "sourceUnit", "sourceLine",
        )]

    stages = ("dependencyAttach", "primaryAttach", "primaryDetach", "dependencyDetach")
    totals = ("benchmarkReads", "eligibility", "attached", "detached", "releasedAllocations", "releasedSlots",
              "liveAllocations", "liveSlots")

    class Report(ctypes.Structure):
        _fields_ = [(name, Stage) for name in stages] + [
            ("benchmarkRawNs", ctypes.c_uint64), ("benchmarkCheckedNs", ctypes.c_uint64),
        ] + [(name, ctypes.c_uint32) for name in totals]

    run = ctypes.WinDLL(str(path)).metalcity_attempt_title_attach_v1
    run.argtypes = [ctypes.c_char_p] + [ctypes.c_void_p] * 4
    run.restype = ctypes.c_int32
    for _ in range(2):
        reports = [(ctypes.c_uint64 * 32)() for _ in range(3)]
        result = Report()
        status = run(identity.encode("ascii"), *reports, ctypes.byref(result))
        print(f"Inspection status {status}")
        for name in stages:
            stage = getattr(result, name)
            print(name, *(f"{field}={getattr(stage, field)}" for field, _ in Stage._fields_))
        print(*(f"{field}={getattr(result, field)}" for field in ("benchmarkRawNs", "benchmarkCheckedNs", *totals)),
              flush=True)
        if status or not result.eligibility or not result.dependencyAttach.outcome or result.liveAllocations or result.liveSlots:
            raise ValueError("Windows real attach prerequisite or cleanup check failed")


if __name__ == "__main__":
    from pathlib import Path

    if len(sys.argv) == 2:
        windows_reference(Path(sys.argv[1]).resolve())
    else:
        windows_lifted_reference(Path(sys.argv[1]).resolve(), *sys.argv[2:])
