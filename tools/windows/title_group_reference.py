"""Windows subprocess for the opt-in guarded DLL session."""
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path, PureWindowsPath
import stat
from tempfile import TemporaryDirectory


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


class StorageReport(ctypes.Structure):
    _fields_ = [("process", ProcessReport)] + fields(ctypes.c_uint32,
        "filesOpened filesClosed fileReads fileError storageProbePassed storageProbeError")


OpenFile = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p,
                           ctypes.POINTER(ctypes.c_uint64))
ReadFile = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64,
                           ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32))
CloseFile = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32)


class FileHost(ctypes.Structure):
    _fields_ = [("context", ctypes.c_void_p), ("open", OpenFile), ("read", ReadFile), ("close", CloseFile)]

class WritableReport(ctypes.Structure):
    _fields_ = [("storage", StorageReport)] + fields(ctypes.c_uint32, "scratchProbePassed scratchProbeError")


ScratchOpen = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p,
                              ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64))
ScratchWrite = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64,
                               ctypes.c_void_p, ctypes.c_uint32)


class ScratchHost(ctypes.Structure):
    _fields_ = [("context", ctypes.c_void_p), ("open", ScratchOpen), ("read", ReadFile),
                ("write", ScratchWrite), ("sync", CloseFile), ("close", CloseFile)]


def scratch_host(root):
    names, files = {}, {}

    @ScratchOpen
    def open_file(_, index, name, write, size):
        key = name.decode("ascii").lower()
        if index >= 8 or index in files or any(key == v[0] for v in files.values()):
            return 5
        path = names.get(key)
        if path is None:
            if not write:
                return 2
            if len(names) >= 8:
                return 4
            path = root / str(len(names))
        try:
            handle = path.open("wb" if write else "rb", buffering=0)
            size[0] = os.fstat(handle.fileno()).st_size
        except OSError:
            return 30
        names[key] = path
        files[index] = key, handle
        return 0

    @ReadFile
    def read_file(_, index, offset, target, length, actual):
        try:
            handle = files[index][1]
            handle.seek(offset)
            data = handle.read(length)
            ctypes.memmove(target, data, len(data))
            actual[0] = len(data)
            return 0
        except (KeyError, OSError):
            return 30

    @ScratchWrite
    def write_file(_, index, offset, source, length):
        limit = 16 * 1024 * 1024
        if length > 4096 or offset + length > limit:
            return 112
        try:
            handle = files[index][1]
            handle.seek(offset)
            return 0 if handle.write(ctypes.string_at(source, length)) == length else 29
        except (KeyError, OSError):
            return 29

    @CloseFile
    def sync(_, index):
        try:
            os.fsync(files[index][1].fileno())
            return 0
        except (KeyError, OSError):
            return 29

    @CloseFile
    def close(_, index):
        try:
            files.pop(index)[1].close()
            return 0
        except (KeyError, OSError):
            return 30

    return ScratchHost(None, open_file, read_file, write_file, sync, close), files

def file_host(root):
    files = {}
    windows_reserved = getattr(os.path, "isreserved", None)

    def identity(info):
        # Windows pathname and descriptor stat can expose different time fields.
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    def regular(path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PermissionError(path)
        return identity(info)

    @OpenFile
    def open_file(_, index, name, size):
        basename = name.decode("ascii")
        path = root / basename
        reserved = windows_reserved(basename) if windows_reserved else PureWindowsPath(basename).is_reserved()
        if path.parent != root or reserved or index in files:
            return 5
        try:
            before = regular(path)
            descriptor = os.open(path, os.O_RDONLY | os.O_BINARY)
            confirmed = False
            try:
                confirmed = identity(os.fstat(descriptor)) == before == regular(path)
            finally:
                if not confirmed:
                    os.close(descriptor)
            if not confirmed:
                return 30
            size[0] = before[2]
            files[index] = path, descriptor, before
            return 0
        except FileNotFoundError:
            return 2
        except PermissionError:
            return 5
        except OSError:
            return 30

    @ReadFile
    def read_file(_, index, offset, target, length, actual):
        if index not in files:
            return 6
        path, descriptor, original = files[index]
        try:
            if regular(path) != original or identity(os.fstat(descriptor)) != original:
                return 30
            os.lseek(descriptor, offset, os.SEEK_SET)
            data = os.read(descriptor, length)
            if regular(path) != original or identity(os.fstat(descriptor)) != original:
                return 30
            ctypes.memmove(target, data, len(data))
            actual[0] = len(data)
            return 0
        except OSError:
            return 30

    @CloseFile
    def close_file(_, index):
        if index not in files:
            return 6
        _, descriptor, _ = files.pop(index)
        try:
            os.close(descriptor)
            return 0
        except OSError:
            return 30

    return FileHost(None, open_file, read_file, close_file), files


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


def run_process(path, identity, main_path, expected, coverage, *, trace=None):
    plan = coverage["modules"]
    names = [entry["name"] for entry in plan]
    library = ctypes.WinDLL(str(path))
    run = library.metalcity_trace_title_attach_v1 if trace else library.metalcity_attempt_title_process_v3
    argtypes = [ctypes.c_char_p, ctypes.POINTER(WritableReport), ctypes.POINTER(Module), ctypes.c_uint32,
                ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(FileHost), ctypes.POINTER(ScratchHost)]
    run.restype = ctypes.c_int32
    if trace:
        target = next((i for i, name in enumerate(names[:-1]) if name.lower() == trace.lower()), None)
        if target is None:
            raise ValueError(f"Trace target is outside the reachable DLL graph: {trace}")
        argtypes.append(ctypes.c_uint32)
    run.argtypes = argtypes
    extra = [target] if trace else []
    host, files = file_host(Path(main_path).resolve().parent)
    with open(main_path, "rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_COPY) as data:
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Mapped executable identity differs from the native plan")
        input_region = (ctypes.c_ubyte * len(data)).from_buffer(data)
        try:
            for _ in range(1 if trace else 2):
                writable, modules = WritableReport(), (Module * len(names))()
                before = memory_snapshot()
                with TemporaryDirectory() as scratch_root:
                    scratch, scratch_files = scratch_host(Path(scratch_root))
                    try:
                        status = run(identity.encode("ascii"), ctypes.byref(writable), modules, len(names),
                                     ctypes.addressof(input_region), len(data), ctypes.byref(host), ctypes.byref(scratch),
                                     *extra)
                        if scratch_files:
                            raise ValueError("Scratch handles leaked")
                    finally:
                        for _, handle in scratch_files.values():
                            handle.close()
                storage = writable.storage
                report = storage.process
                stops = []
                if trace:
                    for name, row in zip(names, modules):
                        for stage_name in ("attach", "detach"):
                            stage = getattr(row, stage_name)
                            if stage.outcome != 12:
                                continue
                            owner = names[stage.status - 1]
                            slot = next(s for s in coverage["slotsByModule"][owner]
                                        if s["iatRVA"] == stage.faultAddress and s["status"] == "unresolved")
                            stops.append({"dll": name, "phase": stage_name, "importOwner": owner,
                                          "provider": slot["provider"], "symbol": slot["symbol"]})
                print(json.dumps({"status": status, **({"traceTarget": trace, "unresolvedAccess": stops} if trace else {}),
                                  **as_dict(report),
                                  "storage": {key: getattr(storage, key) for key in
                                              ("filesOpened", "filesClosed", "fileReads", "fileError",
                                               "storageProbePassed", "storageProbeError")},
                                  "scratchProbePassed": writable.scratchProbePassed,
                                  "scratchProbeError": writable.scratchProbeError,
                                  "memory": {"before": before, "after": memory_snapshot()},
                                  "modules": {name: as_dict(row) for name, row in zip(names, modules)}}, indent=2),
                      flush=True)
                if (status or report.group.registered != len(names) or not report.processContextReady or
                        report.group.liveAllocations or report.group.liveSlots or files or
                        storage.filesOpened != storage.filesClosed or not storage.storageProbePassed or storage.storageProbeError or
                        not writable.scratchProbePassed or writable.scratchProbeError):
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
            for _, descriptor, _ in files.values():
                os.close(descriptor)
            del input_region
