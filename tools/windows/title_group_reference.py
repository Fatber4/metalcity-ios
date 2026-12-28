"""Windows subprocess for the opt-in guarded DLL session."""
import ctypes
import json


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
