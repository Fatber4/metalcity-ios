"""Windows subprocess for the opt-in guarded DLL session."""
import ctypes
import hashlib
import json
import mmap


def fields(kind, names):
    return [(name, kind) for name in names.split()]


class Inspection(ctypes.Structure):
    _fields_ = fields(ctypes.c_uint64, "imageBytes registrationNs relocationNs importNs mappingNs") + fields(
        ctypes.c_uint32, "registered relocations imports bound functions exportsMapped liveAllocations "
        "supported invalidBindings unresolved liveHandles"
    ) + fields(ctypes.c_uint64, "bindingNs")


class Stage(ctypes.Structure):
    _fields_ = fields(ctypes.c_uint64, "elapsedNs memoryChecks faultAddress faultWidth") + fields(
        ctypes.c_uint32, "entryRVA outcome status checkpoints imports faultAccess sourceUnit sourceLine"
    )


class Module(ctypes.Structure):
    _fields_ = [("inspection", Inspection), ("attach", Stage), ("detach", Stage)] + fields(
        ctypes.c_uint32, "crossBindings tlsIndex tlsCallbacks blocker"
    )


class Report(ctypes.Structure):
    _fields_ = fields(ctypes.c_uint64, "elapsedNs imageBytes") + fields(
        ctypes.c_uint32, "registered bound attached detached tlsBlocks liveAllocations liveSlots"
    )


class PairDetails(ctypes.Structure):
    _fields_ = fields(ctypes.c_uint64, "primaryGuestBase dependencyGuestBase") + fields(
        ctypes.c_uint32, "primaryCrossBindings dependencyCrossBindings"
    )


class ProcessReport(ctypes.Structure):
    _fields_ = [("group", Report)] + fields(ctypes.c_uint32, "entryBlocker entryAttempted processContextReady reserved")


class ProcessMemory(ctypes.Structure):
    _fields_ = fields(ctypes.c_uint32, "size pageFaults") + fields(
        ctypes.c_size_t, "peakWorkingSetBytes workingSetBytes peakPagedPoolBytes pagedPoolBytes "
        "peakNonPagedPoolBytes nonPagedPoolBytes pagefileBytes peakPagefileBytes"
    )


def memory_snapshot():
    kernel = ctypes.WinDLL("kernel32", winmode=0x800)
    counters = kernel.K32GetProcessMemoryInfo
    counters.argtypes = [ctypes.c_void_p, ctypes.POINTER(ProcessMemory), ctypes.c_uint32]
    counters.restype = ctypes.c_int32
    memory = ProcessMemory()
    memory.size = ctypes.sizeof(memory)
    if not counters(ctypes.c_void_p(-1), ctypes.byref(memory), memory.size):
        raise ctypes.WinError()
    return {"workingSetBytes": memory.workingSetBytes, "peakWorkingSetBytes": memory.peakWorkingSetBytes}


def as_dict(value):
    return {name: as_dict(item) if isinstance(item, ctypes.Structure) else item
            for name, _ in value._fields_ for item in (getattr(value, name),)}


def run_group(path, identity, names):
    library = ctypes.WinDLL(str(path))
    run = library.metalcity_attempt_title_group_v1
    run.argtypes = [ctypes.c_char_p, ctypes.POINTER(Report), ctypes.POINTER(Module), ctypes.c_uint32]
    run.restype = ctypes.c_int32
    verify_pair = library.metalcity_verify_title_dependency_v2
    verify_pair.argtypes = [ctypes.c_char_p, ctypes.POINTER(Inspection), ctypes.POINTER(Inspection),
                            ctypes.POINTER(PairDetails)]
    verify_pair.restype = ctypes.c_int32
    build = identity.encode("ascii")
    for _ in range(2):
        primary, dependency, details = Inspection(), Inspection(), PairDetails()
        if verify_pair(build, ctypes.byref(primary), ctypes.byref(dependency), ctypes.byref(details)):
            raise ValueError("Paired reference failed within the shared runtime process")
        report, modules = Report(), (Module * len(names))()
        status = run(build, ctypes.byref(report), modules, len(names))
        print(json.dumps({"status": status, **as_dict(report),
                          "modules": {name: as_dict(row) for name, row in zip(names, modules)}}, indent=2), flush=True)
        if status or report.registered != len(names) or report.liveAllocations or report.liveSlots:
            raise ValueError("Guarded DLL session failed registration, binding or cleanup")


def run_process(path, identity, main_path, expected, plan):
    names = [entry["name"] for entry in plan]
    library = ctypes.WinDLL(str(path))
    run = library.metalcity_attempt_title_process_v1
    run.argtypes = [ctypes.c_char_p, ctypes.POINTER(ProcessReport), ctypes.POINTER(Module), ctypes.c_uint32,
                    ctypes.c_void_p, ctypes.c_size_t]
    run.restype = ctypes.c_int32
    with open(main_path, "rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_COPY) as data:
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Mapped executable identity differs from the native plan")
        input_region = (ctypes.c_ubyte * len(data)).from_buffer(data)
        try:
            for _ in range(2):
                report, modules = ProcessReport(), (Module * len(names))()
                before = memory_snapshot()
                status = run(identity.encode("ascii"), ctypes.byref(report), modules, len(names),
                             ctypes.addressof(input_region), len(data))
                print(json.dumps({"status": status, **as_dict(report),
                                  "memory": {"before": before, "after": memory_snapshot()},
                                  "modules": {name: as_dict(row) for name, row in zip(names, modules)}}, indent=2),
                      flush=True)
                if (status or report.group.registered != len(names) or not report.processContextReady or
                        report.group.liveAllocations or report.group.liveSlots):
                    raise ValueError("Guarded executable session failed mapping, binding or cleanup")
                for entry, row in zip(plan, modules):
                    if (row.inspection.imports != entry["imports"] or row.inspection.invalidBindings or
                            row.inspection.unresolved != entry["staticUnresolved"] or
                            row.inspection.bound + row.inspection.unresolved != row.inspection.imports):
                        raise ValueError(f'{entry["name"]}: live import report differs from the private plan')
                main, mapped = plan[-1], modules[-1].inspection
                if (mapped.relocations != main["expectedRelocations"] or mapped.functions != main["selectedFunctions"] or
                        report.entryAttempted or not report.entryBlocker):
                    raise ValueError("Executable mapping or startup gate differs from the checked plan")
        finally:
            del input_region
