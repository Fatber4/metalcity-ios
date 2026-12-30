"""Prepare and package a private, inspection-only title framework."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import struct
import time

import aot_fixture as aot
import ios_toolchain as ios
from analyze_title import PE
import title_aot
from title_checked_runtime import build_runtime_archive, darwin_division_archive
from title_seh import build_fixture, prepare_resume_points, windows_lifted
from title_lifted_memory import instrument_units, patch_host
from title_import_resolver import ImportResolver
from title_unwind_metadata import audit_unwind_metadata

FRAMEWORK = "MetalCityTitleInspection"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_verify_title_imports_v2",)
MULTI_EXPORT = b"_metalcity_verify_title_dependency_v1"
PAIR_DETAILS_EXPORT = b"_metalcity_verify_title_dependency_v2"
ATTACH_EXPORT = b"_metalcity_attempt_title_attach_v1"
GROUP_EXPORT = b"_metalcity_attempt_title_group_v1"
PROCESS_EXPORT = b"_metalcity_attempt_title_process_v1"
STORAGE_EXPORT = b"_metalcity_attempt_title_process_v2"
WRITABLE_EXPORT = b"_metalcity_attempt_title_process_v3"
INTEROP_APP_MARKER = b"MetalCity checked runtime interoperability v1"
WORKER_APP_MARKER = b"Supervised synthetic workers PASS"
GROUP_MAX_LIBRARY = 128 * 1024 * 1024
RUNTIME_REPORT_MARKER = b"MetalCity runtime binding report v1"
INITIALIZATION_REPORT_MARKER = b"MetalCity DLL initialization readiness v1"
INITIALIZATION_MEMORY_MARKER = b"MetalCity initialization memory report v1"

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
for contract, symbol, kind, handler, signature, source in (
    ("processenvironment-l1-1-0", "GetCommandLineA", "COMMAND_LINE_A", "command_line_a", "const char *(void)", "system.rs"),
    ("processenvironment-l1-1-0", "GetCommandLineW", "COMMAND_LINE_W", "command_line_w", "const wchar_t *(void)", "system.rs"),
    ("processthreads-l1-1-0", "GetStartupInfoW", "STARTUP_INFO_W", "startup_info_w", "void (STARTUPINFOW *)", "system.rs"),
    ("processthreads-l1-1-0", "GetProcessId", "GET_PROCESS_ID", "get_process_id", "DWORD (HANDLE)", "system.rs"),
    ("libraryloader-l1-2-0", "GetModuleFileNameA", "MODULE_FILENAME_A", "module_filename_a", "DWORD (HMODULE, LPSTR, DWORD)", "../modules/kernel.rs"),
    ("sysinfo-l1-2-0", "GetSystemTimePreciseAsFileTime", "FILETIME_PRECISE", "filetime", "void (FILETIME *)", "system.rs"),
):
    BINDINGS[f"api-ms-win-core-{contract}.dll", symbol] = (
        kind, f"title_{handler}_import", signature, MS_API,
        "bounded guest process identity, clock or initialized process parameters", f"{POSIX}/{source}::{symbol}",
    )
CRT_API = "https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/"
for symbol, signature, policy in (
    ("malloc", "void *(size_t)", "owned aligned heap block under the session byte and slot budget"),
    ("calloc", "void *(size_t, size_t)", "checked multiplication and zeroed owned allocation"),
    ("free", "void (void *)", "release only an exact live allocation in the shared heap"),
):
    BINDINGS["api-ms-win-crt-heap-l1-1-0.dll", symbol] = (
        symbol.upper(), f"title_{symbol}_import", signature, CRT_API + symbol, policy,
        f"{POSIX}/ucrt/heap.rs::{symbol}",
    )
BINDINGS["api-ms-win-crt-string-l1-1-0.dll", "strncmp"] = (
    "STRNCMP", "title_strncmp_import", "int (const char *, const char *, size_t)",
    CRT_API + "strncmp-wcsncmp-mbsncmp-mbsncmp-l", "checked unsigned-byte reads to NUL, count or diagnostic limit",
    f"{POSIX}/ucrt/string.rs::strncmp",
)
CRT_KINDS = {"MALLOC", "CALLOC", "FREE", "STRNCMP", "STRCPY_S", "ONEXIT_INIT", "INITTERM", "INITTERM_E", "EXECUTE_ONEXIT", "ATOL"}
for symbol, kind, handler, signature in (
    ("strlen", "STRLEN", "strlen", "size_t (const char *)"),
    ("__strncnt", "STRNCNT", "strncnt", "size_t (const char *, size_t)"),
    ("wcslen", "WCSLEN", "wcslen", "size_t (const wchar_t *)"),
    ("wcsnlen", "WCSNLEN", "wcsnlen", "size_t (const wchar_t *, size_t)"),
    ("strcmp", "STRCMP", "strcmp", "int (const char *, const char *)"),
    ("_stricmp", "STRICMP", "stricmp", "int (const char *, const char *)"),
    ("_strnicmp", "STRNICMP", "strnicmp", "int (const char *, const char *, size_t)"),
    ("wcscmp", "WCSCMP", "wcscmp", "int (const wchar_t *, const wchar_t *)"),
    ("strcspn", "STRCSPN", "strcspn", "size_t (const char *, const char *)"),
    ("_wcsdup", "WCSDUP", "wcsdup", "wchar_t *(const wchar_t *)"),
    ("isupper", "ISUPPER", "isupper", "int (int)"),
    ("islower", "ISLOWER", "islower", "int (int)"),
    ("isdigit", "ISDIGIT", "isdigit", "int (int)"),
    ("isspace", "ISSPACE", "isspace", "int (int)"),
    ("isxdigit", "ISXDIGIT", "isxdigit", "int (int)"),
    ("isalpha", "ISALPHA", "isalpha", "int (int)"),
    ("isalnum", "ISALNUM", "isalnum", "int (int)"),
    ("tolower", "TOLOWER", "tolower", "int (int)"),
    ("toupper", "TOUPPER", "toupper", "int (int)"),
):
    BINDINGS["api-ms-win-crt-string-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "bounded guest strings and C locale", f"{POSIX}/ucrt/string.rs::{symbol}",
    )
    CRT_KINDS.add(kind)
BINDINGS["api-ms-win-crt-heap-l1-1-0.dll", "realloc"] = (
    "REALLOC", "title_realloc_import", "void *(void *, size_t)", CRT_API + "realloc",
    "owned guest allocation with failure preserving the existing block", f"{POSIX}/ucrt/heap.rs::realloc",
)
BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", "_errno"] = (
    "ERRNO", "title_errno_import", "int *(void)", CRT_API + "errno",
    "guest thread-owned error slot", f"{POSIX}/ucrt/runtime.rs::_errno",
)
BINDINGS["api-ms-win-core-profile-l1-1-0.dll", "QueryPerformanceFrequency"] = (
    "COUNTER_FREQUENCY", "title_counter_frequency_import", "BOOL (LARGE_INTEGER *)",
    MS_API + "profileapi/nf-profileapi-queryperformancefrequency", "frequency of the guest nanosecond counter",
    POSIX + ".rs::QueryPerformanceFrequency",
)
CRT_KINDS.update({"REALLOC", "ERRNO"})
NARROW_ENV_KINDS = {"INIT_NARROW_ENV", "GET_INITIAL_NARROW_ENV", "NARROW_ENV_SLOT"}
NARROW_ARGV_KINDS = {"CONFIGURE_NARROW_ARGV", "NARROW_ARGC_SLOT", "NARROW_ARGV_SLOT"}
CRT_KINDS.update(NARROW_ENV_KINDS)
CRT_KINDS.update(NARROW_ARGV_KINDS)
CRT_EXIT_KINDS = {"CRT_ATEXIT", "CEXIT", "CRT_AT_QUICK_EXIT", "QUICK_EXIT"}
CRT_KINDS.update(CRT_EXIT_KINDS)
for symbol, kind, handler, signature, evidence in (
    ("_crt_atexit", "CRT_ATEXIT", "crt_atexit", "int (void (*)(void))",
     MS_API + "memory/crtatexit"),
    ("_cexit", "CEXIT", "cexit", "void (void)", CRT_API + "cexit-c-exit"),
    ("_crt_at_quick_exit", "CRT_AT_QUICK_EXIT", "crt_at_quick_exit", "int (void (*)(void))", CRT_API + "atexit"),
    ("quick_exit", "QUICK_EXIT", "quick_exit", "void (int)", CRT_API + "exit-exit-exit"),
):
    BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, evidence,
        "guest process exit stack and registered callback dispatch",
        f"{POSIX}/ucrt/runtime.rs::{symbol}",
    )
for symbol, kind, handler, signature in (
    ("_configure_narrow_argv", "CONFIGURE_NARROW_ARGV", "configure_narrow_argv", "errno_t (_crt_argv_mode)"),
    ("__p___argc", "NARROW_ARGC_SLOT", "narrow_argc_slot", "int *(void)"),
    ("__p___argv", "NARROW_ARGV_SLOT", "narrow_argv_slot", "char ***(void)"),
):
    BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature,
        "https://learn.microsoft.com/en-us/cpp/c-runtime-library/argc-argv-wargv",
        "session-owned narrow argument storage", f"{POSIX}/ucrt/runtime.rs::{symbol}",
    )
for symbol, kind, handler, signature in (
    ("_initialize_narrow_environment", "INIT_NARROW_ENV", "init_narrow_environment", "int (void)"),
    ("_get_initial_narrow_environment", "GET_INITIAL_NARROW_ENV", "get_initial_narrow_environment", "char **(void)"),
    ("__p__environ", "NARROW_ENV_SLOT", "narrow_environment_slot", "char ***(void)"),
):
    BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature,
        "https://learn.microsoft.com/en-us/cpp/c-runtime-library/environ-wenviron",
        "session-owned initial environment and mutable current-vector pointer",
        f"{POSIX}/ucrt/runtime.rs::{symbol}",
    )
BINDINGS["api-ms-win-crt-convert-l1-1-0.dll", "atol"] = (
    "ATOL", "title_atol_import", "long (const char *)",
    CRT_API + "atol-atol-l-wtol-wtol-l", "C-locale decimal prefix, checked guest reads and per-context CRT errno",
    f"{POSIX}/ucrt/convert.rs::parse_int",
)
BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", "_execute_onexit_table"] = (
    "EXECUTE_ONEXIT", "title_execute_onexit_import", "int (_onexit_table_t *)",
    "https://learn.microsoft.com/en-us/cpp/c-runtime-library/execute-onexit-table-initialize-onexit-table-register-onexit-function",
    "owned guest CRT callback allocation and validated lifted targets", f"{POSIX}/ucrt/runtime.rs::_execute_onexit_table",
)
for symbol, kind, signature in (
    ("_initterm", "INITTERM", "void (_PVFV *, _PVFV *)"),
    ("_initterm_e", "INITTERM_E", "int (_PIFV *, _PIFV *)"),
):
    BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = (
        kind, f"title{symbol}_import", signature, CRT_API + "initterm-initterm-e",
        "readable checked callback table and RT_MULTI guest stack",
        f"{POSIX}/ucrt/runtime.rs::{symbol}",
    )
BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", "_initialize_onexit_table"] = (
    "ONEXIT_INIT", "title_onexit_init_import", "int (_onexit_table_t *)",
    CRT_API.rstrip("/").removesuffix("/reference") + "/execute-onexit-table-initialize-onexit-table-register-onexit-function",
    "checked writable Win64 on-exit table", f"{POSIX}/ucrt/runtime.rs::_initialize_onexit_table",
)
BINDINGS["api-ms-win-crt-string-l1-1-0.dll", "strcpy_s"] = (
    "STRCPY_S", "title_strcpy_s_import", "errno_t (char *, size_t, const char *)",
    CRT_API + "strcpy-s-wcscpy-s-mbscpy-s-mbscpy-s-l", "checked narrow source and owned writable destination",
    f"{POSIX}/ucrt/string.rs::strcpy_s",
)
SLIST_KINDS = {"SLIST_INIT", "SLIST_PUSH", "SLIST_FLUSH"}
for symbol, kind, handler, signature in (
    ("InitializeSListHead", "SLIST_INIT", "init", "void (SLIST_HEADER *)"),
    ("InterlockedPushEntrySList", "SLIST_PUSH", "push", "SLIST_ENTRY *(SLIST_HEADER *, SLIST_ENTRY *)"),
    ("InterlockedFlushSList", "SLIST_FLUSH", "flush", "SLIST_ENTRY *(SLIST_HEADER *)"),
):
    BINDINGS["api-ms-win-core-interlocked-l1-1-0.dll", symbol] = (
        kind, f"title_slist_{handler}_import", signature, MS_API + f"interlockedapi/nf-interlockedapi-{symbol.lower()}",
        "16-byte aligned guest list header and entries, shared lock", f"{POSIX}/system.rs::{symbol}",
    )
MODULE_KINDS = {"MODULE_HANDLE_A", "MODULE_HANDLE_W", "MODULE_HANDLE_EX_W", "MODULE_FILENAME", "PROC_ADDRESS"}
BINDINGS["api-ms-win-core-libraryloader-l1-2-0.dll", "DisableThreadLibraryCalls"] = (
    "DISABLE_THREAD_CALLS", "title_disable_thread_calls_import", "BOOL (HMODULE)",
    MS_API + "libloaderapi/nf-libloaderapi-disablethreadlibrarycalls",
    "registered guest DLL and per-module thread notification policy",
    "crates/baremetal-loader/src/native/run.rs::disable_thread_calls",
)
LIFETIME_KINDS = {"LOAD_LIBRARY_A", "LOAD_LIBRARY_W", "LOAD_LIBRARY_EX_A", "LOAD_LIBRARY_EX_W",
                  "FREE_LIBRARY", "FLS_ALLOC", "FLS_FREE", "FLS_GET", "FLS_SET"}
CRITICAL_KINDS = {"CRITICAL_INIT", "CRITICAL_ENTER", "CRITICAL_LEAVE", "CRITICAL_DELETE"}
for symbol, kind, handler, signature in (
    ("InitializeCriticalSectionEx", "CRITICAL_INIT", "init", "BOOL (LPCRITICAL_SECTION, DWORD, DWORD)"),
    ("EnterCriticalSection", "CRITICAL_ENTER", "enter", "void (LPCRITICAL_SECTION)"),
    ("LeaveCriticalSection", "CRITICAL_LEAVE", "leave", "void (LPCRITICAL_SECTION)"),
    ("DeleteCriticalSection", "CRITICAL_DELETE", "delete", "void (LPCRITICAL_SECTION)"),
):
    BINDINGS["api-ms-win-core-synch-l1-1-0.dll", symbol] = (
        kind, f"title_critical_{handler}_import", signature, MS_API + f"synchapi/nf-synchapi-{symbol.lower()}",
        "writable 40-byte critical section and registered guest owner", f"{POSIX}/sync.rs::{symbol}",
    )
for contract, symbol, kind, handler, signature, api in (
    ("libraryloader-l1-2-1", "LoadLibraryA", "LOAD_LIBRARY_A", "load_library_a", "HMODULE (LPCSTR)", "libloaderapi"),
    ("libraryloader-l1-2-1", "LoadLibraryW", "LOAD_LIBRARY_W", "load_library_w", "HMODULE (LPCWSTR)", "libloaderapi"),
    ("libraryloader-l1-2-0", "LoadLibraryExA", "LOAD_LIBRARY_EX_A", "load_library_ex_a", "HMODULE (LPCSTR, HANDLE, DWORD)", "libloaderapi"),
    ("libraryloader-l1-2-0", "LoadLibraryExW", "LOAD_LIBRARY_EX_W", "load_library_ex_w", "HMODULE (LPCWSTR, HANDLE, DWORD)", "libloaderapi"),
    ("libraryloader-l1-2-0", "FreeLibrary", "FREE_LIBRARY", "free_library", "BOOL (HMODULE)", "libloaderapi"),
    ("fibers-l1-1-0", "FlsAlloc", "FLS_ALLOC", "fls_alloc", "DWORD (PFLS_CALLBACK_FUNCTION)", "fibersapi"),
    ("fibers-l1-1-0", "FlsFree", "FLS_FREE", "fls_free", "BOOL (DWORD)", "fibersapi"),
    ("fibers-l1-1-0", "FlsGetValue", "FLS_GET", "fls_get", "PVOID (DWORD)", "fibersapi"),
    ("fibers-l1-1-0", "FlsSetValue", "FLS_SET", "fls_set", "BOOL (DWORD, PVOID)", "fibersapi"),
):
    source = "crates/baremetal-hle/src/modules/kernel.rs" if api == "libloaderapi" else f"{POSIX}/system.rs"
    memory = "live prepared guest DLL registry" if api == "libloaderapi" else "registered guest TEB and bounded FLS table"
    BINDINGS[f"api-ms-win-core-{contract}.dll", symbol] = (
        kind, f"title_{handler}_import", signature, MS_API + f"{api}/nf-{api}-{symbol.lower()}",
        memory, f"{source}::{symbol}",
    )
    if kind in {"LOAD_LIBRARY_W", "LOAD_LIBRARY_EX_A", "FREE_LIBRARY"}:
        BINDINGS["kernel32.dll", symbol] = BINDINGS[f"api-ms-win-core-{contract}.dll", symbol]

BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", "_wassert"] = (
    "WASSERT", "title_wassert_import", "void (const wchar_t *, const wchar_t *, unsigned)",
    CRT_API, "headless guest assertion stops the current supervised scope",
    f"{POSIX}/ucrt/runtime.rs::_wassert",
)
CRT_KINDS.add("WASSERT")
for symbol, kind, handler, signature in (
    ("GetModuleHandleA", "MODULE_HANDLE_A", "module_handle_a", "HMODULE (LPCSTR)"),
    ("GetModuleHandleW", "MODULE_HANDLE_W", "module_handle_w", "HMODULE (LPCWSTR)"),
    ("GetModuleHandleExW", "MODULE_HANDLE_EX_W", "module_handle_ex_w", "BOOL (DWORD, LPCWSTR, HMODULE *)"),
    ("GetModuleFileNameW", "MODULE_FILENAME", "module_filename", "DWORD (HMODULE, LPWSTR, DWORD)"),
    ("GetProcAddress", "PROC_ADDRESS", "proc_address", "FARPROC (HMODULE, LPCSTR)"),
):
    BINDINGS["api-ms-win-core-libraryloader-l1-2-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, MS_API + f"libloaderapi/nf-libloaderapi-{symbol.lower()}",
        "registered guest DLLs, checked names and live export mappings",
        f"crates/baremetal-hle/src/modules/kernel.rs::{symbol}",
    )
HLE_KINDS = ({"THREAD_ID", "GET_LAST_ERROR", "SET_LAST_ERROR", "CURRENT_PROCESS", "PC_TO_FILE_HEADER", "DISABLE_THREAD_CALLS",
              "LOOKUP_FUNCTION", "CAPTURE_CONTEXT", "PROCESSOR_FEATURE"} | SLIST_KINDS | MODULE_KINDS | LIFETIME_KINDS | CRITICAL_KINDS)
FILTER_KINDS = {"SET_UNHANDLED_FILTER", "UNHANDLED_FILTER"}
HLE_KINDS.update(FILTER_KINDS)
for symbol, kind, handler, signature, upstream_symbol in (
    ("SetUnhandledExceptionFilter", "SET_UNHANDLED_FILTER", "set_unhandled_filter",
     "LPTOP_LEVEL_EXCEPTION_FILTER (LPTOP_LEVEL_EXCEPTION_FILTER)", "set_unhandled_filter"),
    ("UnhandledExceptionFilter", "UNHANDLED_FILTER", "unhandled_exception_filter",
     "LONG (EXCEPTION_POINTERS *)", "unhandled"),
):
    BINDINGS["api-ms-win-core-errorhandling-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature,
        MS_API + f"errhandlingapi/nf-errhandlingapi-{symbol.lower()}",
        "guest-process filter registration and checked direct guest-filter dispatch",
        f"crates/baremetal-loader/src/native/seh/dispatch.rs::{upstream_symbol}",
    )
for symbol, kind, handler, evidence in (
    ("EncodePointer", "ENCODE_POINTER", "encode_pointer", "bb432254"),
    ("DecodePointer", "DECODE_POINTER", "decode_pointer", "bb432242"),
):
    HLE_KINDS.add(kind)
    BINDINGS["api-ms-win-core-util-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", "PVOID (PVOID)",
        f"https://learn.microsoft.com/en-us/previous-versions/{evidence}(v=vs.85)",
        "guest-process pointer codec with an OS-generated session cookie",
        f"{POSIX}/system.rs::{symbol} (identity pair reviewed; adapter implements process scope)",
    )

# Dependencies from the paired DLL inventory. These take precedence over
# generic API-set classifications until a working provider is available.
REQUIRED_SUBSYSTEMS = {
    "TerminateProcess": ("guest termination", "requires a guest process stop boundary with host-owned cleanup"),
    "abort": ("guest termination", "requires a nonreturning guest stop path that contains CRT abort to the guest"),
    "terminate": ("guest termination", "requires guest termination and C++ terminate-handler policy"),
    "__stdio_common_vsprintf_s": ("CRT secure formatting", "requires checked Win64 va_list, locale and guest invalid-parameter state"),
    "RtlVirtualUnwind": ("AMD64 frame unwinding", "requires bounded stack reads, chained/v2 unwind data, epilogue handling and checked output records"),
    "RtlUnwind": ("SEH dispatch and continuation", "requires a guest exception dispatcher, termination handlers and lifted landing-pad resume"),
    "RtlUnwindEx": ("SEH dispatch and continuation", "requires verified frame unwinding, guest exception dispatch and lifted landing-pad resume"),
    "RaiseException": ("SEH dispatch and continuation", "requires exception-record creation, handler dispatch and safe continuation on the faulting guest context"),
    "_seh_filter_dll": ("SEH dispatch and continuation", "requires DLL CRT filter behavior and active guest exception dispatch"),
}
BINDINGS["api-ms-win-core-rtlsupport-l1-1-0.dll", "RtlCaptureContext"] = (
    "CAPTURE_CONTEXT", "title_capture_context_import", "void (PCONTEXT)",
    MS_API + "winnt/nf-winnt-rtlcapturecontext", "checked guest return slot, mapped return PC and aligned CONTEXT",
    "crates/baremetal-hle/src/title.rs::arm64::capture_context",
)
BINDINGS["api-ms-win-core-rtlsupport-l1-1-0.dll", "RtlLookupFunctionEntry"] = (
    "LOOKUP_FUNCTION", "title_lookup_function_import", "PRUNTIME_FUNCTION (DWORD64, DWORD64 *, PUNWIND_HISTORY_TABLE)",
    MS_API + "winnt/nf-winnt-rtllookupfunctionentry", "immutable AMD64 exception table of a registered guest image",
    f"{POSIX}/unwinding.rs::rtl_lookup_function_entry",
)
BINDINGS["api-ms-win-core-processthreads-l1-1-1.dll", "IsProcessorFeaturePresent"] = (
    "PROCESSOR_FEATURE", "title_processor_feature_import", "BOOL (DWORD)",
    MS_API + "processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent", "pinned guest CPU feature policy",
    f"{POSIX}/system.rs::IsProcessorFeaturePresent",
)
for contract, symbol, kind, handler, signature, doc, policy, source in (
    ("processthreads-l1-1-0", "GetCurrentThreadId", "THREAD_ID", "thread_id", "DWORD (void)",
     "processthreadsapi/nf-processthreadsapi-getcurrentthreadid", "active guest TEB", ".rs"),
    ("errorhandling-l1-1-0", "GetLastError", "GET_LAST_ERROR", "get_last_error", "DWORD (void)",
     "errhandlingapi/nf-errhandlingapi-getlasterror", "active guest TEB", ".rs"),
    ("errorhandling-l1-1-0", "SetLastError", "SET_LAST_ERROR", "set_last_error", "void (DWORD)",
     "errhandlingapi/nf-errhandlingapi-setlasterror", "active guest TEB", ".rs"),
    ("processthreads-l1-1-0", "GetCurrentProcess", "CURRENT_PROCESS", "current_process", "HANDLE (void)",
     "processthreadsapi/nf-processthreadsapi-getcurrentprocess", "guest pseudo handle", "/system.rs"),
    ("rtlsupport-l1-1-0", "RtlPcToFileHeader", "PC_TO_FILE_HEADER", "pc_to_file_header", "void *(void *, void **)",
     "winnt/nf-winnt-rtlpctofileheader", "registered image and checked aligned guest output", "/unwinding.rs"),
):
    upstream_symbol = "rtl_pc_to_file_header" if kind == "PC_TO_FILE_HEADER" else symbol
    BINDINGS[f"api-ms-win-core-{contract}.dll", symbol] = (
        kind, f"title_{handler}_import", signature, MS_API + doc, policy, POSIX + source + "::" + upstream_symbol,
    )


def binding_for(row):
    key = row["module"].lower(), row["function"]
    return BINDINGS.get(key) or CHECKED_BINDINGS.get(key)


STARTUP_FILE_BINDINGS = {}
for symbol, kind, handler, signature in (
    ("CreateEventW", "CREATE_EVENT_W", "create_event_w", "HANDLE (void *, BOOL, BOOL, const wchar_t *)"),
    ("SetEvent", "SET_EVENT", "set_event", "BOOL (HANDLE)"),
    ("ResetEvent", "RESET_EVENT", "reset_event", "BOOL (HANDLE)"),
    ("WaitForSingleObject", "WAIT_EVENT", "wait_event", "DWORD (HANDLE, DWORD)"),
    ("WaitForSingleObjectEx", "WAIT_EVENT_EX", "wait_event_ex", "DWORD (HANDLE, DWORD, BOOL)"),
):
    adapter = (kind, f"title_{handler}_import", signature, MS_API,
               "process-owned unnamed events and supervised non-alertable waits",
               f"{POSIX}.rs::{symbol}")
    for module in ("api-ms-win-core-synch-l1-1-0.dll", "kernel32.dll"):
        BINDINGS[module, symbol] = adapter

for symbol, kind, handler, contract, signature in (
    ("CreateFileA", "CREATE_FILE_A", "create_file_a", None, "HANDLE (LPCSTR, DWORD, DWORD, void *, DWORD, DWORD, HANDLE)"),
    ("CreateFileW", "CREATE_FILE_W", "create_file_w", "file-l1-1-0", "HANDLE (LPCWSTR, DWORD, DWORD, void *, DWORD, DWORD, HANDLE)"),
    ("CreateFile2", "CREATE_FILE_2", "create_file_2", "file-l1-2-0", "HANDLE (LPCWSTR, DWORD, DWORD, DWORD, const void *)"),
    ("ReadFile", "READ_FILE", "read_file", "file-l1-1-0", "BOOL (HANDLE, void *, DWORD, DWORD *, void *)"),
    ("CloseHandle", "CLOSE_FILE", "close_file", "handle-l1-1-0", "BOOL (HANDLE)"),
    ("GetFileSizeEx", "FILE_SIZE_EX", "file_size_ex", "file-l1-1-0", "BOOL (HANDLE, int64_t *)"),
    ("SetFilePointer", "FILE_SEEK", "file_seek", None, "DWORD (HANDLE, LONG, LONG *, DWORD)"),
    ("SetFilePointerEx", "FILE_SEEK_EX", "file_seek_ex", "file-l1-1-0", "BOOL (HANDLE, int64_t, int64_t *, DWORD)"),
):
    api = "handleapi" if symbol == "CloseHandle" else "fileapi"
    binding = (kind, f"title_{handler}_import", signature, MS_API + f"{api}/nf-{api}-{symbol.lower()}",
               "synchronous read-only access to the selected root, checked guest pointers and owned file handles",
               f"{POSIX}/files.rs::{symbol}")
    STARTUP_FILE_BINDINGS["kernel32.dll", symbol] = binding
    if contract:
        STARTUP_FILE_BINDINGS[f"api-ms-win-core-{contract}.dll", symbol] = binding

# File-backed CRT services are installed only when the process has an SSD host.
for kind, handler, symbol, signature in (
    ("FOPEN", "fopen", "fopen", "void *(const char *, const char *)"),
    ("WFOPEN", "wfopen", "_wfopen", "void *(const wchar_t *, const wchar_t *)"),
    ("FSOPEN", "fsopen", "_fsopen", "void *(const char *, const char *, int)"),
    ("WFSOPEN", "wfsopen", "_wfsopen", "void *(const wchar_t *, const wchar_t *, int)"),
    ("CRT_OPEN", "open", "_open", "int (const char *, int, ...)"),
    ("CRT_WOPEN", "wopen", "_wopen", "int (const wchar_t *, int, ...)"),
    ("FCLOSE", "fclose", "fclose", "int (void *)"),
    ("CRT_CLOSE", "close", "_close", "int (int)"),
    ("FREAD", "fread", "fread", "size_t (void *, size_t, size_t, void *)"),
    ("CRT_READ", "read", "_read", "int (int, void *, unsigned)"),
    ("FGETC", "fgetc", "fgetc", "int (void *)"),
    ("FSEEK", "fseek", "fseek", "int (void *, long, int)"),
    ("FSEEKI64", "fseeki64", "_fseeki64", "int (void *, int64_t, int)"),
    ("LSEEKI64", "lseeki64", "_lseeki64", "int64_t (int, int64_t, int)"),
    ("FTELL", "ftell", "ftell", "long (void *)"),
    ("FTELLI64", "ftelli64", "_ftelli64", "int64_t (void *)"),
    ("FGETPOS", "fgetpos", "fgetpos", "int (void *, int64_t *)"),
    ("FSETPOS", "fsetpos", "fsetpos", "int (void *, const int64_t *)"),
    ("FERROR", "ferror", "ferror", "int (void *)"),
    ("FEOF", "feof", "feof", "int (void *)"),
    ("CLEARERR", "clearerr", "clearerr", "void (void *)"),
    ("REWIND", "rewind", "rewind", "void (void *)"),
):
    STARTUP_FILE_BINDINGS["api-ms-win-crt-stdio-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "read-only binary SSD streams and descriptors under the shared handle and transfer limits",
        f"{POSIX}/ucrt/stdio.rs::{symbol}",
    )
for kind, handler, symbol, signature in (
    ("FWRITE", "fwrite", "fwrite", "size_t (const void *, size_t, size_t, void *)"),
    ("CRT_WRITE", "write", "_write", "int (int, const void *, unsigned)"),
    ("FPUTC", "fputc", "fputc", "int (int, void *)"),
    ("FPUTS", "fputs", "fputs", "int (const char *, void *)"),
    ("FFLUSH", "fflush", "fflush", "int (void *)"),
):
    STARTUP_FILE_BINDINGS["api-ms-win-crt-stdio-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "bounded buffered binary writes in session scratch storage",
        f"{POSIX}/ucrt/stdio.rs::{symbol}",
    )
STARTUP_FILE_BINDINGS["api-ms-win-crt-stdio-l1-1-0.dll", "__acrt_iob_func"] = (
    "ACRT_IOB", "title_acrt_iob_import", "FILE *(unsigned)", CRT_API,
    "stable process stream tokens, headless stdin, private bounded stdout and stderr",
    f"{POSIX}/ucrt/stdio.rs::__acrt_iob_func",
)
for kind, handler, symbol, signature in (
    ("CALLNEWH", "callnewh", "_callnewh", "int (size_t)"),
    ("SET_NEW_MODE", "set_new_mode", "_set_new_mode", "int (int)"),
    ("QUERY_NEW_MODE", "query_new_mode", "_query_new_mode", "int (void)"),
    ("SET_NEW_HANDLER", "set_new_handler", "_set_new_handler", "void *(void *)"),
    ("QUERY_NEW_HANDLER", "query_new_handler", "_query_new_handler", "void *(void)"),
):
    BINDINGS["api-ms-win-crt-heap-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "session-owned handler and allocation mode, checked guest callbacks with bounded retries",
        (f"{POSIX}/ucrt/heap.rs::{symbol}" if kind != "QUERY_NEW_HANDLER"
         else f"{POSIX}/ucrt/heap.rs::_set_new_handler"),
    )
    if kind in {"SET_NEW_HANDLER", "QUERY_NEW_HANDLER"}:
        BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = BINDINGS[
            "api-ms-win-crt-heap-l1-1-0.dll", symbol
        ]
    CRT_KINDS.add(kind)
for kind, handler, symbol, signature in (
    ("SET_PRIORITY_BOOST", "set_priority_boost", "SetProcessPriorityBoost", "BOOL (HANDLE, BOOL)"),
    ("GET_PRIORITY_BOOST", "get_priority_boost", "GetProcessPriorityBoost", "BOOL (HANDLE, BOOL *)"),
):
    binding = (kind, f"title_{handler}_import", signature,
               MS_API + f"processthreadsapi/nf-processthreadsapi-{symbol.lower()}",
               "guest process pseudo-handle and guest priority policy state",
               f"{POSIX}/system.rs::SetProcessPriorityBoost")
    STARTUP_FILE_BINDINGS["api-ms-win-core-processthreads-l1-1-2.dll", symbol] = binding
    STARTUP_FILE_BINDINGS["kernel32.dll", symbol] = binding

for symbol, kind, handler, signature in (
    ("XMemAllocDefault", "XMEM_ALLOC_DEFAULT", "alloc_default", "void *(size_t, uint64_t)"),
    ("XMemFreeDefault", "XMEM_FREE_DEFAULT", "free_default", "void (void *, uint64_t)"),
    ("XMemIsToolsMemAvailable", "XMEM_TOOLS_AVAILABLE", "tools_available", "BOOL (void)"),
):
    BINDINGS["xmem.dll", symbol] = (kind, f"title_xmem_{handler}_import", signature,
        "https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3",
        "bounded default CPU heap, matching attributes and retail tools-memory status",
        f"crates/baremetal-hle/src/modules/xmem.rs::{symbol}")
for symbol, suffix, signature in (
    ("InitializeCriticalSection", "BASIC", "void (LPCRITICAL_SECTION)"),
    ("InitializeCriticalSectionAndSpinCount", "SPIN", "BOOL (LPCRITICAL_SECTION, DWORD)"),
):
    binding = (f"CRITICAL_INIT_{suffix}", f"title_critical_init_{suffix.lower()}_import", signature,
               MS_API + f"synchapi/nf-synchapi-{symbol.lower()}", "registered guest critical section and host lock",
               f"{POSIX}/sync.rs::{symbol}")
    BINDINGS["api-ms-win-core-synch-l1-1-0.dll", symbol] = binding
    BINDINGS["kernel32.dll", symbol] = binding


CHECKED_BINDINGS = {
    **{
        (module, api): (kind, handler, signature, MS_API + reference,
                        "registered guest image and bounded exception session",
                        "crates/baremetal-loader/src/native/seh/dispatch.rs")
        for module, api, kind, handler, signature, reference in (
            ("api-ms-win-core-errorhandling-l1-1-0.dll", "RaiseException", "RAISE_EXCEPTION",
             "title_raise_exception_import", "void (DWORD, DWORD, DWORD, const ULONG_PTR *)",
             "errhandlingapi/nf-errhandlingapi-raiseexception"),
            ("api-ms-win-core-rtlsupport-l1-1-0.dll", "RtlUnwind", "RTL_UNWIND",
             "title_rtl_unwind_import", "void (void *, void *, EXCEPTION_RECORD *, void *)",
             "winnt/nf-winnt-rtlunwind"),
            ("api-ms-win-core-rtlsupport-l1-1-0.dll", "RtlUnwindEx", "RTL_UNWIND_EX",
             "title_rtl_unwind_ex_import", "void (void *, void *, EXCEPTION_RECORD *, void *, CONTEXT *, UNWIND_HISTORY_TABLE *)",
             "winnt/nf-winnt-rtlunwindex"),
        )
    },
    ("api-ms-win-crt-runtime-l1-1-0.dll", "_seh_filter_dll"): (
        "SEH_FILTER_DLL", "title_seh_filter_dll_import", "int (unsigned long, EXCEPTION_POINTERS *)",
        "https://learn.microsoft.com/cpp/c-runtime-library/reference/seh-filter-dll-seh-filter-exe",
        "default DLL CRT disposition, continue exception search",
        f"{POSIX}/ucrt/runtime.rs::_seh_filter_dll",
    ),
    ("api-ms-win-crt-stdio-l1-1-0.dll", "__stdio_common_vsprintf_s"): (
        "SECURE_FORMAT", "title_secure_format_import",
        "int (uint64_t, char *, size_t, const char *, _locale_t, va_list)",
        "https://learn.microsoft.com/cpp/c-runtime-library/reference/vsprintf-s-vsprintf-s-l-vswprintf-s-vswprintf-s-l",
        "checked Win64 va_list, strings and output, default locale/options",
        f"{POSIX}/ucrt/{{stdio,format,convert}}.rs",
    ),
    ("api-ms-win-core-rtlsupport-l1-1-0.dll", "RtlVirtualUnwind"): (
        "VIRTUAL_UNWIND", "title_virtual_unwind_import",
        "PEXCEPTION_ROUTINE (DWORD, DWORD64, DWORD64, PRUNTIME_FUNCTION, PCONTEXT, PVOID *, PDWORD64, PKNONVOLATILE_CONTEXT_POINTERS)",
        MS_API + "winnt/nf-winnt-rtlvirtualunwind",
        "immutable registered image metadata, owned stack and checked CONTEXT outputs",
        "crates/baremetal-loader/src/native/seh/unwind.rs::virtual_unwind",
    ),
    ("api-ms-win-core-processthreads-l1-1-0.dll", "TerminateProcess"): (
        "TERMINATE_PROCESS", "title_terminate_process_import", "BOOL (HANDLE, UINT)",
        MS_API + "processthreadsapi/nf-processthreadsapi-terminateprocess",
        "supervised guest process pseudo handle only",
        "crates/baremetal-hle/src/modules/kernel.rs::TerminateProcess",
    ),
    **{
        ("api-ms-win-crt-runtime-l1-1-0.dll", name): (
            name.upper(), f"title_{name}_import", "void (void)",
            f"https://learn.microsoft.com/cpp/c-runtime-library/reference/{name}",
            "supervised default CRT guest termination policy",
            f"{POSIX}/ucrt/runtime.rs::{name}",
        ) for name in ("abort", "terminate")
    },
}

for kind, handler, symbol, signature in (
    ("VSPRINTF", "vsprintf", "__stdio_common_vsprintf", "int (uint64_t, char *, size_t, const char *, void *, va_list)"),
    ("VSWPRINTF", "vswprintf", "__stdio_common_vswprintf", "int (uint64_t, wchar_t *, size_t, const wchar_t *, void *, va_list)"),
    ("VSWPRINTF_S", "vswprintf_s", "__stdio_common_vswprintf_s", "int (uint64_t, wchar_t *, size_t, const wchar_t *, void *, va_list)"),
    ("VSNPRINTF_S", "vsnprintf_s", "__stdio_common_vsnprintf_s", "int (uint64_t, char *, size_t, size_t, const char *, void *, va_list)"),
    ("VSNWPRINTF_S", "vsnwprintf_s", "__stdio_common_vsnwprintf_s", "int (uint64_t, wchar_t *, size_t, size_t, const wchar_t *, void *, va_list)"),
    ("VFPRINTF", "vfprintf", "__stdio_common_vfprintf", "int (uint64_t, FILE *, const char *, void *, va_list)"),
):
    adapter = (kind, f"title_{handler}_import", signature, CRT_API,
               "bounded checked Win64 arguments and C locale; stream writes require private scratch storage",
               f"{POSIX}/ucrt/stdio.rs::{symbol}")
    table = STARTUP_FILE_BINDINGS if kind == "VFPRINTF" else CHECKED_BINDINGS
    table["api-ms-win-crt-stdio-l1-1-0.dll", symbol] = adapter
    CRT_KINDS.add(kind)
for kind, handler, symbol, signature in (
    ("REGISTER_ONEXIT", "register_onexit", "_register_onexit_function", "int (void *, void (*)(void))"),
    ("INVALID_PARAMETER", "invalid_parameter", "_invalid_parameter", "void (void *, void *, void *, unsigned, uintptr_t)"),
    ("INVALID_PARAMETER_NOINFO", "invalid_parameter_noinfo", "_invalid_parameter_noinfo", "void (void)"),
    ("INVALID_PARAMETER_NORETURN", "invalid_parameter_noinfo_noreturn", "_invalid_parameter_noinfo_noreturn", "void (void)"),
    ("INVOKE_WATSON", "invoke_watson", "_invoke_watson", "void (void *, void *, void *, unsigned, uintptr_t)"),
    ("SET_INVALID_PARAMETER_HANDLER", "set_invalid_parameter_handler", "_set_invalid_parameter_handler", "void *(void *)"),
    ("GET_INVALID_PARAMETER_HANDLER", "get_invalid_parameter_handler", "_get_invalid_parameter_handler", "void *(void)"),
    ("SET_THREAD_INVALID_PARAMETER_HANDLER", "set_thread_local_invalid_parameter_handler", "_set_thread_local_invalid_parameter_handler", "void *(void *)"),
    ("GET_THREAD_INVALID_PARAMETER_HANDLER", "get_thread_local_invalid_parameter_handler", "_get_thread_local_invalid_parameter_handler", "void *(void)"),
    ("GET_ERRNO", "get_errno", "_get_errno", "int (int *)"),
    ("SET_ERRNO", "set_errno", "_set_errno", "int (int)"),
):
    CHECKED_BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "guest-owned CRT state and supervised callback or process termination",
        f"{POSIX}/ucrt/runtime.rs::{symbol}",
    )
    CRT_KINDS.add(kind)
for kind, handler, symbol, signature, contract in (
    ("CURRENT_THREAD", "current_thread", "GetCurrentThread", "HANDLE (void)", "l1-1-0"),
    ("GET_THREAD_PRIORITY", "get_thread_priority", "GetThreadPriority", "int (HANDLE)", "l1-1-0"),
    ("SET_THREAD_PRIORITY", "set_thread_priority", "SetThreadPriority", "BOOL (HANDLE, int)", "l1-1-0"),
    ("GET_THREAD_STACK_LIMITS", "get_thread_stack_limits", "GetCurrentThreadStackLimits", "void (uintptr_t *, uintptr_t *)", "l1-1-1"),
):
    adapter = (kind, f"title_{handler}_import", signature,
               MS_API + f"processthreadsapi/nf-processthreadsapi-{symbol.lower()}",
               "active guest thread and isolated priority state", f"{POSIX}/system.rs::{symbol}")
    CHECKED_BINDINGS[f"api-ms-win-core-processthreads-{contract}.dll", symbol] = adapter
    CHECKED_BINDINGS["kernel32.dll", symbol] = adapter

CHECKED_BINDINGS["d3d12_xs.dll", "D3D12SerializeVersionedRootSignature"] = (
    "SERIALIZE_ROOT_SIGNATURE", "title_serialize_root_signature_import",
    "HRESULT (const D3D12_VERSIONED_ROOT_SIGNATURE_DESC *, ID3DBlob **, ID3DBlob **)",
    MS_API + "d3d12/nf-d3d12-d3d12serializeversionedrootsignature",
    "bounded upstream-compatible RTS0 payload and checked guest ID3DBlob ownership",
    "crates/baremetal-gpu/src/rootser.rs::serialize_to",
)
CHECKED_BINDINGS["xmem.dll", "XMemVirtualQuery"] = (
    "XMEM_VIRTUAL_QUERY", "title_xmem_virtual_query_import", "BOOL (HANDLE, const void *, void *)",
    "https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3",
    "isolated process and registered guest stack, image sections and heap; untracked addresses fail",
    "crates/baremetal-hle/src/modules/xmem_posix.rs::XMemVirtualQuery",
)
for kind, handler, symbol, signature in (
    ("WCS_CPY_S", "wcs_cpy_s", "wcscpy_s", "int (wchar_t *, size_t, const wchar_t *)"),
    ("WCS_CAT_S", "wcs_cat_s", "wcscat_s", "int (wchar_t *, size_t, const wchar_t *)"),
    ("STR_CAT_S", "str_cat_s", "strcat_s", "int (char *, size_t, const char *)"),
    ("STRN_CPY_S", "strn_cpy_s", "strncpy_s", "int (char *, size_t, const char *, size_t)"),
):
    CHECKED_BINDINGS["api-ms-win-crt-string-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "bounded checked writable destination, validated source and guest invalid-parameter policy",
        f"{POSIX}/ucrt/string.rs::{symbol}",
    )
    CRT_KINDS.add(kind)


for kind, handler, symbol, contract, signature, source in (
    ("DEBUG_STRING_A", "debug_string_a", "OutputDebugStringA", "debug-l1-1-0", "void (const char *)", "modules/kernel.rs"),
    ("DEBUG_STRING_W", "debug_string_w", "OutputDebugStringW", "debug-l1-1-0", "void (const wchar_t *)", "modules/kernel.rs"),
    ("DEBUGGER_PRESENT", "debugger_present", "IsDebuggerPresent", "debug-l1-1-0", "BOOL (void)", "modules/kernel.rs"),
    ("SRW_ACQUIRE", "srw_acquire", "AcquireSRWLockExclusive", "synch-l1-1-0", "void (void *)", "host_posix/sync.rs"),
    ("SRW_RELEASE", "srw_release", "ReleaseSRWLockExclusive", "synch-l1-1-0", "void (void *)", "host_posix/sync.rs"),
    ("SRW_TRY", "srw_try", "TryAcquireSRWLockExclusive", "synch-l1-1-0", "BOOLEAN (void *)", "host_posix/sync.rs"),
    ("SRW_INIT", "srw_init", "InitializeSRWLock", "synch-l1-1-0", "void (void *)", "host_posix/sync.rs"),
    ("CV_SLEEP_SRW", "cv_sleep_srw", "SleepConditionVariableSRW", "synch-l1-2-0", "BOOL (void *, void *, DWORD, ULONG)", "host_posix/sync.rs"),
    ("CV_INIT", "cv_init", "InitializeConditionVariable", "synch-l1-2-0", "void (void *)", "host_posix/sync.rs"),
    ("CV_WAKE_ONE", "cv_wake_one", "WakeConditionVariable", "synch-l1-2-0", "void (void *)", "host_posix/sync.rs"),
    ("CV_WAKE_ALL", "cv_wake_all", "WakeAllConditionVariable", "synch-l1-2-0", "void (void *)", "host_posix/sync.rs"),
    ("CRITICAL_TRY", "critical_try", "TryEnterCriticalSection", "synch-l1-1-0", "BOOL (void *)", "host_posix/sync.rs"),
    ("CV_SLEEP_CS", "cv_sleep_cs", "SleepConditionVariableCS", "synch-l1-2-0", "BOOL (void *, void *, DWORD)", "host_posix/sync.rs"),
):
    adapter = (kind, f"title_{handler}_import", signature, MS_API,
               "bounded checked guest debug output or exclusive synchronization",
               f"crates/baremetal-hle/src/{source}::{symbol}")
    CHECKED_BINDINGS[f"api-ms-win-core-{contract}.dll", symbol] = adapter
    CHECKED_BINDINGS["kernel32.dll", symbol] = adapter

for kind, handler, symbol, contract, signature in (
    ("ISNAN", "isnan", "_isnan", "math", "int (double)"),
    ("WCSTOK_S", "wcstok_s", "wcstok_s", "string", "wchar_t *(wchar_t *, const wchar_t *, wchar_t **)"),
    ("STRTOK_S", "strtok_s", "strtok_s", "string", "char *(char *, const char *, char **)"),
):
    CHECKED_BINDINGS[f"api-ms-win-crt-{contract}-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "checked Win64 scalar or caller-owned bounded CRT token cursor",
        f"{POSIX}/ucrt/{contract}.rs::{symbol}",
    )
    CRT_KINDS.add(kind)

# Windows long and unsigned long stay 32 bit in the Win64 guest ABI.
for kind, handler, symbol, signature in (
    ("STRTOL", "strtol", "strtol", "long (const char *, char **, int)"),
    ("STRTOUL", "strtoul", "strtoul", "unsigned long (const char *, char **, int)"),
    ("STRTOLL", "strtoll", "strtoll", "long long (const char *, char **, int)"),
    ("STRTOLL", "strtoll", "_strtoi64", "int64_t (const char *, char **, int)"),
    ("STRTOULL", "strtoull", "strtoull", "unsigned long long (const char *, char **, int)"),
    ("STRTOULL", "strtoull", "_strtoui64", "uint64_t (const char *, char **, int)"),
    ("WCSTOULL", "wcstoull", "wcstoull", "unsigned long long (const wchar_t *, wchar_t **, int)"),
    ("ATOI", "atoi", "atoi", "int (const char *)"),
    ("ATOLL", "atoll", "atoll", "long long (const char *)"),
    ("WTOI", "wtoi", "_wtoi", "int (const wchar_t *)"),
):
    CHECKED_BINDINGS["api-ms-win-crt-convert-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "bounded checked input and end pointer, C-locale integer grammar, guest errno",
        f"{POSIX}/ucrt/convert.rs::parse_int",
    )
    CRT_KINDS.add(kind)

for kind, handler, symbol, signature in (
    ("LOCALE_LOCK", "locale_lock", "_lock_locales", "void (void)"),
    ("LOCALE_UNLOCK", "locale_unlock", "_unlock_locales", "void (void)"),
    ("SETLOCALE", "setlocale", "setlocale", "char *(int, const char *)"),
    ("LOCALECONV", "localeconv", "localeconv", "struct lconv *(void)"),
    ("LOCALE_PCTYPE", "locale_pctype", "__pctype_func", "const unsigned short *(void)"),
    ("LOCALE_NAMES", "locale_names", "___lc_locale_name_func", "const wchar_t *const *(void)"),
    ("LOCALE_CODEPAGE", "locale_codepage", "___lc_codepage_func", "unsigned (void)"),
    ("LOCALE_CODEPAGE", "locale_codepage", "___lc_collate_cp_func", "unsigned (void)"),
    ("LOCALE_MB_MAX", "locale_mb_max", "___mb_cur_max_func", "int (void)"),
):
    CHECKED_BINDINGS["api-ms-win-crt-locale-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API,
        "checked guest C-locale values and bounded recursive locale locking",
        f"{POSIX}/ucrt/string.rs::{symbol}",
    )

for kind, handler, symbol, contract, signature, policy in (
    ("WCSTOMBS", "wcstombs", "wcstombs", "convert", "size_t (char *, const wchar_t *, size_t)", "checked C-locale byte conversion"),
    ("MBSTOWCS", "mbstowcs", "mbstowcs", "convert", "size_t (wchar_t *, const char *, size_t)", "checked C-locale byte conversion"),
    ("BTOWC", "btowc", "btowc", "convert", "wint_t (int)", "C-locale byte or WEOF"),
    ("WCTOB", "wctob", "wctob", "convert", "int (wint_t)", "C-locale byte or EOF"),
    ("STRERROR", "strerror", "strerror", "string", "char *(int)", "Windows C-locale error text in guest-owned thread storage"),
    ("CEILF", "ceilf", "ceilf", "math", "float (float)", "typed XMM return"),
    ("LOG", "log", "log", "math", "double (double)", "typed XMM and guest errno"),
    ("LOGF", "logf", "logf", "math", "float (float)", "typed XMM and guest errno"),
    ("POW", "pow", "pow", "math", "double (double, double)", "typed XMM and guest errno"),
    ("POWF", "powf", "powf", "math", "float (float, float)", "typed XMM and guest errno"),
    ("LDEXP", "ldexp", "ldexp", "math", "double (double, int)", "typed XMM, Win64 exponent and guest errno"),
    ("FREXP", "frexp", "frexp", "math", "double (double, int *)", "typed XMM and checked exponent output"),
):
    CHECKED_BINDINGS[f"api-ms-win-crt-{contract}-l1-1-0.dll", symbol] = (
        kind, f"title_{handler}_import", signature, CRT_API, policy,
        f"{POSIX}/ucrt/{contract}.rs::{symbol}",
    )
    CRT_KINDS.add(kind)

# The runtime API-set export also forwards to the UCRT strerror implementation.
CHECKED_BINDINGS["api-ms-win-crt-runtime-l1-1-0.dll", "strerror"] = (
    CHECKED_BINDINGS["api-ms-win-crt-string-l1-1-0.dll", "strerror"]
)

# The direct Kernel32 name and its public API-set contract share the same
# Win64 signature. Only explicit aliases reuse the existing guest policy.
for contract, symbols in (
    ("processthreads-l1-1-0", ("GetCurrentThreadId", "GetCurrentProcessId", "GetStartupInfoW", "TerminateProcess", "GetCurrentProcess")),
    ("synch-l1-1-0", ("DeleteCriticalSection", "EnterCriticalSection", "LeaveCriticalSection")),
    ("errorhandling-l1-1-0", ("GetLastError", "SetUnhandledExceptionFilter", "UnhandledExceptionFilter")),
    ("libraryloader-l1-2-0", ("GetProcAddress", "DisableThreadLibraryCalls", "LoadLibraryExW", "GetModuleFileNameW", "GetModuleHandleW")),
    ("interlocked-l1-1-0", ("InitializeSListHead",)),
    ("sysinfo-l1-1-0", ("GetSystemTimeAsFileTime",)),
    ("profile-l1-1-0", ("QueryPerformanceCounter",)),
    ("processthreads-l1-1-1", ("IsProcessorFeaturePresent",)),
    ("rtlsupport-l1-1-0", ("RtlVirtualUnwind", "RtlLookupFunctionEntry", "RtlCaptureContext")),
):
    for symbol in symbols:
        key = f"api-ms-win-core-{contract}.dll", symbol
        CHECKED_BINDINGS["kernel32.dll", symbol] = BINDINGS.get(key) or CHECKED_BINDINGS[key]


def import_support(row):
    binding = binding_for(row)
    if binding:
        if binding[0] in CRT_KINDS or binding[0] in {"SECURE_FORMAT", "ABORT", "TERMINATE", "SEH_FILTER_DLL"}:
            return "bounded CRT provider"
        if binding[0] in HLE_KINDS:
            return "bounded HLE provider"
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
        if kind in ("MALLOC", "CALLOC", "FREE"):
            result.update(runtimeState="shared session-owned heap, 64 live blocks and 1 MiB maximum",
                          executionLimit="guest CRT errno, new-handler modes and general heap integration pending")
        if kind in HLE_KINDS:
            result.update(runtimeState=memory, executionLimit="inspection session or synthetic guest only")
        if kind == "CAPTURE_CONTEXT":
            result.update(executionLimit="lifted GPR and XMM snapshot, upstream control-state defaults, no unwind or context restore")
        if kind in FILTER_KINDS:
            result.update(executionLimit="explicit top-level filter call only; no automatic exception delivery or context restore")
        if kind in SLIST_KINDS:
            result.update(executionLimit="matching HLE list operations only, no native or inline header access")
        if kind == "STRCPY_S":
            result.update(executionLimit="guest CRT errno and invalid-parameter callbacks pending")
        if kind == "ATOL":
            result.update(runtimeState="CRT errno owned by the active guest context",
                          executionLimit="C locale, 64 KiB scan limit, guest invalid-parameter callbacks pending")
        if kind in NARROW_ENV_KINDS:
            result.update(executionLimit="explicit empty guest environment; no host environment inheritance or getenv/putenv provider")
        if kind in NARROW_ARGV_KINDS:
            result.update(executionLimit="isolated DLL session with one literal program name; no host command line or filesystem expansion")
        if kind in MODULE_KINDS:
            result.update(executionLimit="prepared ASCII DLL names and direct exports, no guest EXE or host loading")
        if kind == "DISABLE_THREAD_CALLS":
            result.update(executionLimit="guest thread notice policy only; static TLS is rejected and process attach is unchanged")
        if kind in LIFETIME_KINDS:
            result.update(executionLimit=("already mapped guest DLLs, normal load options, session-owned references"
                                          if kind.startswith("LOAD_") else
                                          "per-TEB FLS; explicit free callbacks only, no guest thread or fiber exit hook"))
        if kind in ("INITTERM", "INITTERM_E"):
            result.update(executionLimit="bounded callback table and live registered lifted targets only; disabled by the real inspection entry point")
        if kind == "EXECUTE_ONEXIT":
            result.update(executionLimit="session-owned callback storage and reverse dispatch; callback mutations of the table are rejected")
        if kind in CRT_EXIT_KINDS:
            result.update(executionLimit="bounded process callback stack; the current guest session provides no stream handles")
        if kind == "SECURE_FORMAT":
            result.update(executionLimit="default C locale/options, bounded strings, guest errno; no guest invalid-parameter callback")
        if kind == "VIRTUAL_UNWIND":
            result.update(executionLimit="one registered frame, optional nonvolatile-pointer output must be null; no handler execution or continuation")
        if kind in {"TERMINATE_PROCESS", "ABORT", "TERMINATE"}:
            result.update(executionLimit="owned guest session only; default termination policy, no user signal or C++ terminate-handler registration")
        if kind in {"RAISE_EXCEPTION", "RTL_UNWIND", "RTL_UNWIND_EX"}:
            result.update(executionLimit="bounded software exceptions and verified live lifted pads; unsupported dispositions and C++ consolidation stop the session")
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
        elif symbol == "__C_specific_handler":
            result.update(upstream=f"{POSIX}.rs::exceptions",
                          remainingBlocker="requires guest SEH and unwind context")
        elif symbol == "__std_type_info_destroy_list":
            result.update(remainingBlocker="requires a compatible registered CRT provider with RTTI allocation ownership")
        else:
            blockers = {
                "api-ms-win-core-rtlsupport-": ("host_posix/unwinding.rs", "requires guest unwind tables, context and continuation support"),
                "api-ms-win-core-errorhandling-": ("host_posix.rs", "requires owned guest TEB last-error or SEH dispatch state"),
                "api-ms-win-core-interlocked-": ("host_posix/system.rs", "requires an aligned, shared atomic Win64 SLIST representation"),
                "api-ms-win-core-synch-": ("host_posix/sync.rs", "requires guest critical-section ownership, waiters and thread identity"),
                "api-ms-win-core-fibers-": ("host_posix/system.rs", "requires guest FLS slots, per-thread values and teardown callbacks"),
                "api-ms-win-core-util-": ("host_posix.rs", "requires matching process pointer encoding and decoding state"),
                "api-ms-win-core-processthreads-": ("host_posix.rs", "requires guest process handles, isolated exit or guest CPU feature policy"),
                "api-ms-win-crt-stdio-": ("host_posix/ucrt/stdio.rs", "requires checked Win64 va_list and CRT format semantics"),
                "api-ms-win-crt-convert-": ("host_posix/ucrt/convert.rs", "requires bounded string parsing and matching CRT errno"),
                "api-ms-win-crt-string-": ("host_posix/ucrt/string.rs", "requires bounded destination and CRT invalid-parameter policy"),
            }
            for prefix, (source, blocker) in blockers.items():
                if module.startswith(prefix):
                    result.update(upstream="crates/baremetal-hle/src/" + source, remainingBlocker=blocker)
                    break
        if symbol in REQUIRED_SUBSYSTEMS:
            subsystem, blocker = REQUIRED_SUBSYSTEMS[symbol]
            result.update(requiredSubsystem=subsystem, remainingBlocker=blocker)
    return result


def inventory_missing(report, upstream):
    """Reclassify the unresolved slots from a previously prepared pair."""
    pinned_sources = sorted((upstream / "crates/baremetal-hle/src").rglob("*.rs"))
    search = [(path.relative_to(upstream).as_posix(), path.read_text(encoding="utf-8").splitlines())
              for path in pinned_sources]
    implementations = {}
    for requester, key in (("primary", "imports"), ("dependency", "dependencyImports")):
        for row in report.get(key) or []:
            if not row.get("remainingBlocker"):
                continue
            identity = (row["module"].lower(), row["function"])
            if identity not in implementations:
                updated = audit_import(row)
                symbol = re.escape(identity[1])
                exact = re.compile(r'\bfn\s+' + symbol + r'\s*\(')
                export = re.compile(r'"' + symbol + r'"\s*=>')
                matches = []
                for path, lines in search:
                    for number, line in enumerate(lines, start=1):
                        if exact.search(line) or export.search(line):
                            matches.append(dict(path=path, line=number, kind="handler" if exact.search(line) else "dispatch"))
                adapted = binding_for(row) is not None
                category = ("adapter implemented" if adapted else "upstream adaptation required" if matches
                            else "no exact upstream handler established")
                implementations[identity] = dict(
                    dll=identity[0], symbol=identity[1], importKind=updated["importKind"],
                    requiredSignature=updated["signature"], signatureEvidence=updated.get("signatureEvidence"),
                    provider=updated["provider"], upstream=updated.get("upstream"),
                    requiredSubsystem=updated.get("requiredSubsystem"),
                    upstreamEvidence=matches, runtimeState=updated.get("runtimeState"),
                    approach=category, remainingBlocker=updated["remainingBlocker"], requests=[],
                )
            implementations[identity]["requests"].append(dict(
                module=requester, iatRVA=row["iatRVA"], previousStatus=row["bindingStatus"],
            ))
    groups = sorted(implementations.values(), key=lambda row: (row["dll"], row["symbol"]))
    return dict(schemaVersion=1, baselineIdentity=report["identity"], upstreamRevision=aot.REVISION,
                unresolvedSlots=sum(len(item["requests"]) for item in groups), uniqueImports=len(groups),
                bySubsystem=dict(Counter(item["requiredSubsystem"] or "unclassified" for item in groups)),
                byApproach=dict(Counter(item["approach"] for item in groups)), implementations=groups)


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


def previous_build(previous):
    prior = json.loads((previous / "report.json").read_text(encoding="utf-8"))
    if prior["schemaVersion"] != 1 or prior["upstreamRevision"] != aot.REVISION or any(
        prior["stages"][stage]["status"] != "passed" for stage in title_aot.STAGES
    ):
        raise ValueError("Expected a complete local AOT report from the pinned compiler")
    original_arm = ios.read_library(previous / "analysis.dylib")
    ios.inspect_macho(original_arm, expected_install_name=title_aot.INSTALL_NAME, required_exports=(b"_rt_unit",))
    return prior, sha256(original_arm).hexdigest()


def plan_metadata(data, current, prior, functions):
    bindings = prior["imports"]
    preferred, image, sections, fixups, slots = image_plan(data, current, bindings)
    if current["relocations"] != prior["selected"]["relocations"] or len(slots) != prior["selected"]["importSlots"]:
        raise ValueError("Relocation or import count differs from the prior report")
    exports = sorted({row["rva"] for row in current["exports"] if not row["forwarded"] and
                      any(start <= row["rva"] < start + size and flags & 0x20000000
                          for start, size, flags in sections)})
    if not set(exports).issubset(functions):
        raise ValueError("An executable export has no lifted function")
    return preferred, image, sections, fixups, slots, exports


def image_header(label, plan, functions, bindings, targets, module_name, metadata, resume_points=(),
                 provider_indices=None, external=None):
    preferred, image, sections, fixups, slots, exports = plan
    entry = int(metadata["entryRVA"], 16)
    lifted_entry = entry if entry in functions else 0

    def array(ctype, name, rows):
        return f"static const {ctype} {label}_{name}[] = {{ {', '.join(rows) or '0'} }};\n"

    def c_string(name):
        return '"' + "".join(f"\\{byte:03o}" for byte in name.encode("ascii")) + '"'

    named_exports = []
    for row in metadata["exports"]:
        if row["forwarded"]:
            continue
        # A PE export can have multiple names or be reachable only by ordinal.
        for name in row["names"] or [None]:
            if name is None or name.isascii():
                literal = "NULL" if name is None else c_string(name)
                named_exports.append(f"{{{literal},{row['ordinal']}u,{row['rva']}u}}")

    table_rva = metadata["exceptionDirectoryRVA"]
    table_bytes = metadata["exceptionDirectoryBytes"]
    if external:
        # A partial executable slice has no checked unwind metadata yet.
        table_rva = table_bytes = 0
    if table_rva or table_bytes:
        if (table_rva % 4 or not table_rva or not table_bytes or table_bytes % 12 or
                not any(start <= table_rva and table_rva + table_bytes <= start + size and
                        flags & 0x40000000 and not flags & 0xa0000000 for start, size, flags in sections)):
            raise ValueError("Invalid AMD64 exception table range")
        previous_end = 0
        for offset in range(table_rva, table_rva + table_bytes, 12):
            begin, end, unwind = struct.unpack_from("<III", image, offset)
            if not previous_end <= begin < end <= len(image) or not 0 < unwind < len(image):
                raise ValueError("Invalid or overlapping AMD64 runtime function entry")
            previous_end = end

    kinds = ["TITLE_IMPORT_" + (binding[0] if binding else "UNSUPPORTED") for binding in bindings]
    provider_indices = provider_indices if provider_indices is not None else [0] * len(slots)
    if external:
        raw_pe, slot_values = external
        image_source = "NULL"
        image_size, header_bytes = raw_pe.image_size, raw_pe.headers
        initial = [value for _, value in slot_values]
        backing = ""
    else:
        image_source = f"{label}_bytes"
        image_size, header_bytes = len(image), PE(BytesIO(image), len(image)).headers
        initial = [struct.unpack_from("<Q", image, slot)[0] for slot in slots]
        backing = (f"static const u8 {label}_bytes[{len(image)}] = {{\n" +
                   ",\n".join(f"[{i}]={byte}" for i, byte in enumerate(image) if byte) + "\n};\n")
    return (
        f"extern const RtUnit {label}_rt_unit;\n"
        + backing +
        array("TitleSection", "sections", ["{" + ",".join(map(str, row)) + "}" for row in sections]) +
        array("TitleFixup", "fixups", [f"{{{slot},{target}}}" for slot, target in fixups]) +
        array("TitleImport", "imports", [f"{{{slot},{kind},{target},{provider},{original}ull}}"
                                       for slot, kind, target, provider, original in
                                       zip(slots, kinds, targets, provider_indices, initial, strict=True)]) +
        array("u32", "functions", list(map(str, functions))) +
        array("u32", "exports", list(map(str, exports))) +
        array("TitleNamedExport", "named_exports", named_exports) +
        array("TitleResumePoint", "resume_points", [f"{{{owner}u,{pad}u}}" for owner, pad in resume_points]) +
        f"static const TitleImage {label}_image = {{\n"
        f"    &{label}_rt_unit, {image_source}, {image_size}ull, {preferred}ull, {header_bytes}u,\n"
        f"    {label}_sections, {len(sections)}, {label}_fixups, {len(fixups)},\n"
        f"    {label}_imports, {len(slots)}, {label}_functions, {len(functions)}, "
        f"{label}_exports, {len(exports)}, {c_string(module_name)}, "
        f"{label}_named_exports, {len(named_exports)}, {table_rva}u, {table_bytes // 12}u, "
        f"{lifted_entry}u, {int(metadata['tls'])}, {label}_resume_points, {len(resume_points)}u\n}};\n"
    )


def lift_dependency(experiment, scratch, compiler, pe_path, previous, prior):
    data, meta = title_aot.check_input(pe_path, {"sha256": prior["inputSHA256"]})
    folder = scratch / "dependency"
    folder.mkdir()
    pe_copy = folder / "input.pe"
    pe_copy.write_bytes(data)
    functions_log = experiment.command("lift", "dependency-funcs", [compiler, "funcs", pe_copy])
    functions = functions_log.read_text(encoding="utf-8").splitlines()
    if functions != (previous / "funcs.log").read_text(encoding="utf-8").splitlines() or not (
        0 < len(functions) <= title_aot.MAX_FUNCTIONS and all(re.fullmatch(r"0x[0-9a-f]+", f) for f in functions)
    ):
        raise ValueError("Dependency function discovery differs from its prior report")
    log = experiment.command("lift", "dependency-lift", [compiler, "lift-split", pe_copy, folder, "64"])
    units = sorted(folder.glob("tu_*.c"))
    match = re.search(r"(\d+) functions, (\d+) lifted, (\d+) stubbed, (\d+) units", log.read_text(encoding="utf-8"))
    if not match or tuple(map(int, match.groups())) != (len(functions), len(functions), 0, len(units)) or not units:
        raise ValueError("Dependency does not have a complete stub-free lift")
    # The table declares alternate entry points and landing pads beyond `funcs`.
    table_symbols = re.findall(r"^void ((?:f|pad)_[0-9a-f_]+)\(Cpu \*c\);$",
                               (folder / "table.c").read_text(encoding="utf-8"), re.MULTILINE)
    if not {f"f_{f[2:]}" for f in functions}.issubset(table_symbols):
        raise ValueError("Dependency table omits a discovered function")
    generated = [*units, folder / "table.c", folder / "rt_unit.c"]
    if sum(path.stat().st_size for path in generated) > title_aot.MAX_GENERATED:
        raise ValueError("Dependency generated source exceeds the AOT budget")
    sources = namespace_lifted_sources(generated, table_symbols, "dependency", scratch)
    return data, meta, [int(f, 16) for f in functions], sources


def namespace_lifted_sources(generated, table_symbols, prefix, scratch):
    names = ["IMG", "rt_table", "rt_table_n", "rt_unit", "rt_image_id", *sorted(set(table_symbols))]
    defines = "".join(f"#define {name} {prefix}_{name}\n" for name in names).encode("ascii")
    sources = []
    for path in generated:
        output = scratch / f"{prefix}_{path.name}"
        output.write_bytes(defines + path.read_bytes())
        sources.append(output)
    return sources


def initialization_plan(primary, dependency):
    """Derive a pair-only attach plan from normal imports and lifted entry RVAs."""
    modules = {}
    edges = {}
    names = {report["selected"]["path"].lower(): role
             for role, (report, _) in (("primary", primary), ("dependency", dependency))}
    for role, (report, functions) in (("primary", primary), ("dependency", dependency)):
        selected = report["selected"]
        entry = int(selected["entryRVA"], 16)
        modules[role] = dict(entryRVA=entry, entryPointPresent=entry != 0,
                             entryPointLifted=entry != 0 and entry in functions,
                             tls=selected["tls"], exceptionBytes=selected["exceptionBytes"],
                             delayImportsPresent=selected["delayImportsPresent"])
        edges[role] = {names[row["module"].lower()] for row in report["imports"]
                       if row["module"].lower() in names}
    order = []
    pending = dict(edges)
    while pending:
        ready = [role for role, dependencies in pending.items() if dependencies.issubset(order)]
        if not ready:
            break
        order.extend(ready)
        for role in ready:
            del pending[role]
    return dict(order=order if not pending else [], cycle=bool(pending), modules=modules)


def prepare(pe_path, previous, output, upstream, llvm, dependency=None, startup_batch=None,
            include_executable=False, trace_modules=()):
    if trace_modules and (os.name != "nt" or not include_executable or not startup_batch):
        raise ValueError("DLL traces require Windows and a private executable startup batch")
    prior, original_digest = previous_build(previous)
    bindings = prior["imports"]
    _, meta = title_aot.check_input(pe_path, {"sha256": prior["inputSHA256"]})
    if meta["tls"] != prior["selected"]["tls"] or meta["exceptionDirectoryBytes"] != prior["selected"]["exceptionBytes"]:
        raise ValueError("TLS or exception metadata differs from the AOT report")
    root = (aot.ROOT / "build/title-inspection").resolve()
    if not root.is_relative_to(aot.ROOT / "build") or not output.is_relative_to(root) or output == root:
        raise ValueError("Choose a fresh output subdirectory of build/title-inspection")
    output.mkdir(parents=True, exist_ok=False)
    if include_executable and not startup_batch:
        raise ValueError("The executable slice requires a startup batch")
    if startup_batch and not dependency:
        raise ValueError("The startup batch requires the paired reference diagnostic")
    timeout = 900 if startup_batch else 120
    experiment = title_aot.Experiment(output, timeout)
    compiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", aot.ROOT / "build/title-aot-cargo")).resolve())
    compiler_hash = aot.digest(compiler)
    if compiler_hash != prior["compilerSHA256"]:
        raise ValueError("Compiler binary differs from the AOT report. Regenerate the local AOT report with this compiler.")
    experiment.deadline = time.monotonic() + timeout
    manifest = dict(schemaVersion=1, abiVersion=2, upstreamRevision=aot.REVISION, peSHA256=prior["inputSHA256"],
                    priorArmSHA256=original_digest, compilerSHA256=compiler_hash,
                    initializationEnabled=False, importsBound=0, tls=meta["tls"],
                    exceptionBytes=meta["exceptionDirectoryBytes"])

    def adapt(scratch, data, current):
        function_list = (output / "funcs.log").read_text(encoding="utf-8").splitlines()
        if function_list != (previous / "funcs.log").read_text(encoding="utf-8").splitlines():
            raise ValueError("Function discovery differs from the original AOT run")
        functions = [int(value, 16) for value in function_list]
        plan = plan_metadata(data, current, prior, functions)
        preferred, image, sections, fixups, slots, exports = plan
        unwind_evidence = {"primary": audit_unwind_metadata(
            image, sections, current["exceptionDirectoryRVA"], current["exceptionDirectoryBytes"], functions
        )}
        planned = [binding_for(row) for row in bindings]
        audit = [audit_import(row) for row in bindings]
        targets = [0] * len(bindings)
        sources = []
        dependency_header = ""
        dependency_resume = []
        dependency_audit = None
        init_plan = None
        if dependency:
            dep_pe, dep_previous = dependency
            if dep_pe.name.lower() == pe_path.name.lower():
                raise ValueError("Prepared DLLs must have distinct guest names")
            dep_prior, _ = previous_build(dep_previous)
            if dep_prior["compilerSHA256"] != compiler_hash or dep_prior["inputSHA256"] == prior["inputSHA256"]:
                raise ValueError("Dependency must be a distinct PE lifted by the same pinned compiler")
            dep_data, dep_meta, dep_functions, sources = lift_dependency(
                experiment, scratch, compiler, dep_pe, dep_previous, dep_prior)
            if not PE(BytesIO(dep_data), len(dep_data)).characteristics & 0x2000 or (dep_prior["selected"].get("path") and
               dep_pe.name.lower() != Path(dep_prior["selected"]["path"]).name.lower()):
                raise ValueError("A matching DLL is required for the dependency")
            if (scratch / "rt.h").read_bytes() != (scratch / "dependency/rt.h").read_bytes():
                raise ValueError("Dependency uses a different runtime ABI")
            dep_plan = plan_metadata(dep_data, dep_meta, dep_prior, dep_functions)
            dependency_resume = prepare_resume_points(
                [path for path in sources if path.name.startswith("dependency_tu_")],
                scratch / "dependency_table.c", dep_plan[0],
            )
            unwind_evidence["dependency"] = audit_unwind_metadata(
                dep_plan[1], dep_plan[2], dep_meta["exceptionDirectoryRVA"],
                dep_meta["exceptionDirectoryBytes"], dep_functions
            )
            dep_bindings = dep_prior["imports"]
            resolver = ImportResolver([dict(dep_meta, path=dep_pe.name)])
            primary_facts, _ = title_aot.module_facts(dict(current, path=pe_path.name), resolver)
            dependency_facts, _ = title_aot.module_facts(dict(dep_meta, path=dep_pe.name), resolver)
            init_plan = initialization_plan((dict(selected=primary_facts, imports=bindings), functions),
                                            (dict(selected=dependency_facts, imports=dep_bindings), dep_functions))
            manifest["initializationPlan"] = {
                **init_plan,
                "modules": {role: {key: value for key, value in facts.items() if key != "entryRVA"}
                            for role, facts in init_plan["modules"].items()},
            }
            dep_providers = [binding_for(row) for row in dep_bindings]
            dependency_audit = [audit_import(row) for row in dep_bindings]
            for index, row in enumerate(bindings):
                if planned[index] or row["module"].lower() != dep_pe.name.lower() or row["function"].startswith("#"):
                    continue
                resolved = resolver.resolve(row["module"], row["function"])
                if (resolved["status"] == "local export candidate" and len(resolved["chain"]) == 1 and
                   resolved["rva"] in dep_plan[-1]):
                    targets[index] = resolved["rva"]
                    audit[index].update(bindingStatus="lifted dependency export", importKind="function",
                                        callingConvention="Win64 guest-to-guest", provider=resolved["target"],
                                        providerRVA=resolved["rva"], remainingBlocker=None)
            manifest["dependency"] = dict(peSHA256=dep_prior["inputSHA256"], imageBytes=len(dep_plan[1]),
                                          relocationCount=len(dep_plan[3]), importCount=len(dep_plan[4]),
                                          importsSupported=sum(item is not None for item in dep_providers),
                                          functionCount=len(dep_functions), codeExportCount=len(dep_plan[-1]),
                                          crossBindings=0, tls=dep_meta["tls"], exceptionBytes=dep_meta["exceptionDirectoryBytes"],
                                          liftedSourceSHA256={path.name: aot.digest(path) for path in sources})
            manifest.update(pairDetailsVersion=2, crossBindings=sum(target != 0 for target in targets))
            dependency_header = image_header("dependency", dep_plan, dep_functions, dep_providers,
                                             [0] * len(dep_bindings), dep_pe.name, dep_meta, dependency_resume)
        primary_resume = prepare_resume_points(sorted(scratch.glob("tu_*.c")), scratch / "table.c", preferred)
        seh_data, seh_meta, seh_functions, seh_sources = build_fixture(experiment, compiler, scratch, llvm)
        # Allow these callbacks only in the project-owned worker fixture.
        worker_fixture_kinds = {
            ("api-ms-win-core-processthreads-l1-1-0.dll", "CreateThread"): "WORKER_CREATE",
            ("api-ms-win-crt-runtime-l1-1-0.dll", "_beginthreadex"): "WORKER_BEGIN_CRT",
            ("api-ms-win-crt-runtime-l1-1-0.dll", "_endthreadex"): "WORKER_END_CRT",
            ("kernel32.dll", "ResumeThread"): "WORKER_RESUME",
            ("kernel32.dll", "WaitForSingleObject"): "WORKER_WAIT",
            ("kernel32.dll", "GetExitCodeThread"): "WORKER_EXIT_CODE",
            ("kernel32.dll", "CloseHandle"): "WORKER_CLOSE",
        }
        seh_bindings = []
        for row in seh_meta["imports"]:
            kind = worker_fixture_kinds.get((row["module"].lower(), row["function"]))
            seh_bindings.append((kind,) if kind else binding_for(row))
        if not all(seh_bindings):
            raise ValueError("Synthetic exception fixture has an unsupported import")
        seh_inventory = dict(imports=seh_meta["imports"],
                             selected=dict(relocations=seh_meta["relocations"], importSlots=len(seh_bindings)))
        seh_plan = plan_metadata(seh_data, seh_meta, seh_inventory, seh_functions)
        seh_table = seh_sources[-2]
        seh_resume = prepare_resume_points(seh_sources[:-2], seh_table, seh_plan[0])
        if len(seh_resume) < 2:
            raise ValueError("Synthetic exception fixture lost its lifted landing pads")
        seh_symbols = re.findall(r"^void ((?:f|pad)_[0-9a-f_]+)\(Cpu \*c\);$",
                                 seh_table.read_text(encoding="utf-8"), re.MULTILINE)
        sources.extend(namespace_lifted_sources(seh_sources, seh_symbols, "seh", scratch))
        seh_header = image_header("seh", seh_plan, seh_functions, seh_bindings,
                                  [0] * len(seh_bindings), seh_meta["path"], seh_meta, seh_resume)
        seh_entry = next(row["rva"] for row in seh_meta["exports"] if "seh_guest" in row["names"])
        memory_entry = next(row["rva"] for row in seh_meta["exports"] if "memory_guest" in row["names"])
        tls_entry = next(row["rva"] for row in seh_meta["exports"] if "tls_probe" in row["names"])
        tls_callback = next(row["rva"] for row in seh_meta["exports"] if "tls_fixture_callback" in row["names"])
        thread_loop = next(row["rva"] for row in seh_meta["exports"] if "thread_loop" in row["names"])
        thread_create = next(row["rva"] for row in seh_meta["exports"] if "thread_create_guest" in row["names"])
        thread_exit = next(row["rva"] for row in seh_meta["exports"] if "thread_exit_guest" in row["names"])
        fls_destructor = next(row["rva"] for row in seh_meta["exports"] if "thread_fls_destructor" in row["names"])
        crt_assert = next(row["rva"] for row in seh_meta["exports"] if "crt_assert_guest" in row["names"])
        crt_quick = next(row["rva"] for row in seh_meta["exports"] if "crt_quick_guest" in row["names"])
        thread_handle = next(row["rva"] for row in seh_meta["exports"] if "thread_handle_guest" in row["names"])
        thread_dllmain = next(row["rva"] for row in seh_meta["exports"] if "thread_notice_dllmain" in row["names"])
        group_header = ""
        if startup_batch:
            from title_group_plan import build_group

            group_header, group_sources, group_modules, unresolved_groups, slots_by_module = build_group(
                experiment, scratch, compiler, *startup_batch,
                (dict(current, path=pe_path.name), functions, primary_resume),
                (dict(dep_meta, path=dep_pe.name), dep_functions, dependency_resume),
                (scratch / "rt.h").read_bytes(),
                include_executable=include_executable,
            )
            sources.extend(group_sources)
            manifest["startupModules"] = group_modules
            missing_slots = sum(module["staticUnresolved"] for module in group_modules)
            if missing_slots != sum(row["slots"] for rows in unresolved_groups.values() for row in rows):
                raise ValueError("Unresolved startup groups do not reconcile to the binding plan")
            unique_unresolved = {(slot["provider"].lower(), slot["symbol"])
                                 for slots in slots_by_module.values() for slot in slots if slot["status"] == "unresolved"}
            (output / "startup-import-coverage.json").write_text(json.dumps({
                "modules": group_modules, "unresolvedSlots": missing_slots, "groups": unresolved_groups,
                "uniqueUnresolvedImports": len(unique_unresolved), "slotsByModule": slots_by_module,
            }, indent=2) + "\n", encoding="utf-8")
            if include_executable:
                manifest["startupProcessVersion"] = 3
                manifest["startupBinaryStreamProbe"] = True
                manifest["startupInteropProbe"] = True
        instrumented = [*scratch.glob("tu_*.c"), *(path for path in sources if "_tu_" in path.name)]
        manifest["liftedMemoryInstrumentation"] = instrument_units(instrumented)
        supported = sum(binding is not None or target != 0 for binding, target in zip(planned, targets))
        attach_eligible = bool(
            dependency and pe_path.name.lower() in {"amd_fidelityfx_loader_xbox.dll", "vcruntime140_1.dll"}
            and dep_pe.name.lower() == "vcruntime140.dll"
            and init_plan["order"] == ["dependency", "primary"]
            and all(module["entryPointLifted"] and not module["tls"] and not module["delayImportsPresent"]
                    for module in init_plan["modules"].values())
            and supported == len(slots)
            and manifest["dependency"]["importsSupported"] == manifest["dependency"]["importCount"]
        )
        if attach_eligible:
            manifest["controlledAttachVersion"] = 1
            manifest["attachModuleNames"] = {"primary": pe_path.name, "dependency": dep_pe.name}
        manifest["importsSupported"] = supported
        manifest["runtimeAdapterChecks"] = 1
        manifest["exceptionDispatchChecks"] = 1
        manifest["memoryRollbackChecks"] = 9
        manifest["staticTLSFixtureVersion"] = 1
        manifest["supervisedWorkerProbe"] = True
        manifest["workerCleanupProbe"] = True
        manifest["exceptionFixtureSHA256"] = sha256(seh_data).hexdigest()
        manifest["runtimeAdapterSourcesSHA256"] = {
            name: aot.digest(ios.FIXTURES / name) for name in (
                "title_checked_runtime.h", "title_checked_runtime_probe.h",
                "title_checked_runtime.rs", "title_checked_alloc.rs",
                "title_checked_printf.rs", "title_checked_unwind.rs",
                "title_boundary_scope.h", "title_win64_varargs.h",
                "title_seh.h", "title_seh_probe.h", "title_seh_guest.s", "title_boundary_stack.h",
                "title_lifted_memory.h", "title_memory_guard.h", "title_real_attach.h", "title_attach_sequence.h",
                "title_tls_session.h", "title_group_runtime.h", "title_crt_text_imports.h",
                "title_process_image.h", "title_process_state.h", "title_file_imports.h", "title_crt_streams.h",
                "title_crt_parameters.h", "title_crt_secure_strings.h", "title_root_signature.h", "title_xmem_query.h",
                "title_diagnostic_imports.h", "title_srw_imports.h", "title_crt_integer_imports.h",
                "title_worker_session.h", "title_worker_probe.h", "title_event_imports.h",
                "title_crt_locale_imports.h", "title_crt_math_imports.h",
            )
        }
        manifest.update(imageBytes=len(image), relocationCount=len(fixups), importCount=len(slots),
                        functionCount=len(functions), codeExportCount=len(exports),
                        importStatuses=dict(Counter(row["resolution"]["status"] for row in bindings)),
                        bindingStatuses=dict(Counter(row["bindingStatus"] for row in audit)),
                        adapterSHA256=aot.digest(ios.FIXTURES / "title_inspection.c"),
                        dispatchValidationSHA256=aot.digest(ios.FIXTURES / "title_dispatch_validation.h"),
                        systemImportsSHA256=aot.digest(ios.FIXTURES / "title_system_imports.h"),
                        moduleImportsSHA256=aot.digest(ios.FIXTURES / "title_module_imports.h"),
                        initializerImportsSHA256=aot.digest(ios.FIXTURES / "title_initializer_imports.h"),
                        exceptionFiltersSHA256=aot.digest(ios.FIXTURES / "title_exception_filters.h"),
                        flsImportsSHA256=aot.digest(ios.FIXTURES / "title_fls_imports.h"),
                        criticalImportsSHA256=aot.digest(ios.FIXTURES / "title_critical_imports.h"),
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
            "dependencyImports": dependency_audit,
            "initializationPlan": init_plan,
            "exceptionMetadataAudit": unwind_evidence,
            "liftedLandingPads": {"primary": primary_resume, "dependency": dependency_resume, "fixture": seh_resume},
            "dependencyImportCounts": None if dependency_audit is None else {
                "discovered": len(dependency_audit),
                "supported": manifest["dependency"]["importsSupported"],
                "unresolved": len(dependency_audit) - manifest["dependency"]["importsSupported"],
                "bound": None,
            },
            "unresolvedBySubsystem": dict(Counter(
                row["module"].lower() for row in [*audit, *(dependency_audit or [])] if row["remainingBlocker"]
            )),
            "sections": current["sections"], "exports": current["exports"],
            "preferredBase": preferred, "referenceBase": reference_base,
            "relocations": [dict(slotRVA=slot, original=preferred + target, referenceRelocated=reference_base + target)
                            for slot, target in fixups],
        }, indent=2), encoding="utf-8")

        header = f'static const char title_identity[] = "{identity}";\n'
        header += image_header("primary", plan, functions, planned, targets, pe_path.name, current, primary_resume)
        header += f"#define TITLE_HAS_DEPENDENCY {int(bool(dependency))}\n" + dependency_header + seh_header
        header += f"#define TITLE_SEH_FIXTURE_ENTRY {seh_entry}u\n"
        header += f"#define TITLE_MEMORY_FIXTURE_ENTRY {memory_entry}u\n"
        header += f"#define TITLE_TLS_FIXTURE_ENTRY {tls_entry}u\n"
        header += f"#define TITLE_TLS_FIXTURE_CALLBACK {tls_callback}u\n"
        header += f"#define TITLE_THREAD_LOOP {thread_loop}u\n"
        header += f"#define TITLE_THREAD_CREATE {thread_create}u\n"
        header += f"#define TITLE_THREAD_EXIT {thread_exit}u\n"
        header += f"#define TITLE_THREAD_FLS_DESTRUCTOR {fls_destructor}u\n"
        header += f"#define TITLE_CRT_ASSERT {crt_assert}u\n"
        header += f"#define TITLE_CRT_QUICK {crt_quick}u\n"
        header += f"#define TITLE_THREAD_HANDLE {thread_handle}u\n"
        header += f"#define TITLE_THREAD_DLLMAIN {thread_dllmain}u\n"
        header += f"#define TITLE_ATTACH_ELIGIBLE {int(attach_eligible)}\n"
        header += group_header
        # Upstream emits primary names unprefixed.
        header = "#define primary_rt_unit rt_unit\n" + header
        (scratch / "title_image.h").write_text(header, encoding="utf-8")
        shutil.copyfile(aot.ROOT / "SSDProbe/Sources/TitleInspectionABI.h", scratch / "TitleInspectionABI.h")
        shutil.copyfile(ios.FIXTURES / "title_system_imports.h", scratch / "title_system_imports.h")
        shutil.copyfile(ios.FIXTURES / "title_module_imports.h", scratch / "title_module_imports.h")
        shutil.copyfile(ios.FIXTURES / "title_initializer_imports.h", scratch / "title_initializer_imports.h")
        shutil.copyfile(ios.FIXTURES / "title_exception_filters.h", scratch / "title_exception_filters.h")
        shutil.copyfile(ios.FIXTURES / "title_fls_imports.h", scratch / "title_fls_imports.h")
        shutil.copyfile(ios.FIXTURES / "title_critical_imports.h", scratch / "title_critical_imports.h")
        shutil.copyfile(ios.FIXTURES / "title_dispatch_validation.h", scratch / "title_dispatch_validation.h")
        from title_boundary import install_trap_hook

        for name in ("title_boundary_scope.h", "title_win64_varargs.h", "title_checked_runtime.h",
                     "title_checked_runtime_probe.h", "title_seh.h", "title_seh_probe.h", "title_boundary_stack.h",
                     "title_lifted_memory.h", "title_memory_guard.h", "title_real_attach.h", "title_attach_sequence.h",
                     "title_tls_session.h", "title_group_runtime.h", "title_crt_text_imports.h",
                     "title_process_image.h", "title_process_state.h", "title_file_imports.h", "title_crt_streams.h",
                     "title_crt_parameters.h", "title_crt_secure_strings.h", "title_root_signature.h", "title_xmem_query.h",
                     "title_diagnostic_imports.h", "title_srw_imports.h", "title_crt_integer_imports.h",
                     "title_worker_session.h", "title_worker_probe.h", "title_event_imports.h",
                     "title_crt_locale_imports.h", "title_crt_math_imports.h"):
            shutil.copyfile(ios.FIXTURES / name, scratch / name)
        shutil.copyfile(aot.ROOT / "SSDProbe/Sources/TitleBoundaryABI.h", scratch / "TitleBoundaryABI.h")
        adapter = scratch / "title_inspection.c"
        adapter.write_bytes(b"#define TITLE_CHECKED_RUNTIME\n" + (ios.FIXTURES / adapter.name).read_bytes())
        install_trap_hook(scratch / "rt_host.c", adapter)
        host_path = scratch / "rt_host.c"
        host = patch_host(host_path.read_text(encoding="utf-8")).encode("utf-8")
        resume = b"void rt_resume(const u64 *gpr, const X128 *xmm, u64 rip, u64 ret) {"
        jump = b"  longjmp(fr->jb, 1);"
        if host.count(resume) != 1 or host.count(jump) != 1:
            raise ValueError("Pinned lifted resume signature changed")
        host_path.write_bytes(host.replace(
            resume, b"static void title_resume_guard(const u64 *gpr, u64 target);\n"
            + resume + b"\n  title_resume_guard(gpr, rip);",
        ).replace(jump, b"#ifdef _WIN32\n" + jump + b"\n#else\n  _longjmp(fr->jb, 1);\n#endif"))
        rt_header = scratch / "rt.h"
        rt_body = rt_header.read_bytes()
        signature = b"u64 entry_rsp; Cpu *cur;"
        if rt_body.count(signature) != 1:
            raise ValueError("Pinned lifted frame layout changed")
        rt_header.write_bytes(rt_body.replace(signature, b"u64 entry_rsp, title_owner; Cpu *cur;"))
        if os.name == "nt":
            windows_lifted(experiment, scratch, upstream, llvm,
                           [*sorted(scratch.glob("tu_*.c")), scratch / "table.c", scratch / "rt_unit.c", *sources],
                           instrumented, identity, bool(dependency), attach_eligible,
                           manifest.get("startupModules"),
                           startup_batch[0] if include_executable else None, trace_modules)
        archive = build_runtime_archive(experiment, scratch, upstream)
        archives = (archive,)
        providers = ("_metalcity_secure_format", "_metalcity_buffer_format", "_metalcity_virtual_unwind")
        if startup_batch:
            archives += (darwin_division_archive(experiment, llvm),)
            providers += ("___divti3",)
        if dependency:
            experiment.passed("lift", dependencyFunctionCount=len(dep_functions), dependencyStubCount=0)
        return dict(install_name=INSTALL_NAME, exports=inspection_exports(manifest),
                    additional_sources=sources,
                    maximum_library=GROUP_MAX_LIBRARY if startup_batch else ios.MAX_LIBRARY,
                    instrumented_sources=instrumented,
                    native_archives=archives,
                    archive_providers=providers,
                    archive_host_symbols=("_posix_memalign", "__Unwind_Resume", "_memmove", "_memcmp"),
                    extra_host_symbols=("_arc4random_buf", "_calloc", "_clock_gettime", "_free", "_getpid", "_memcmp", "_nanosleep", "_strcmp",
                                        "_pthread_mutex_init", "_pthread_mutex_destroy", "_pthread_mutex_trylock",
                                        "_pthread_create", "_pthread_join", "_ceilf", "_log", "_logf", "_pow",
                                        "_powf", "_ldexp", "_frexp", "_strlen", "__longjmp"))

    if not title_aot.run(experiment, pe_path, dict(path=pe_path.name, sha256=prior["inputSHA256"]),
                         compiler, upstream, llvm, None, inspection_adapter=adapt):
        raise ValueError(experiment.report["error"])
    library = ios.read_library(output / "analysis.dylib", GROUP_MAX_LIBRARY if startup_batch else ios.MAX_LIBRARY)
    exports = inspection_exports(manifest)
    ios.inspect_macho(library, expected_install_name=INSTALL_NAME, required_exports=exports, forbid_initializers=True)
    manifest.update(librarySHA256=sha256(library).hexdigest(), libraryBytes=len(library))
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def inspection_exports(manifest):
    exports = EXPORTS
    if "dependency" in manifest:
        exports += (MULTI_EXPORT,)
    if manifest.get("pairDetailsVersion") == 2:
        exports += (PAIR_DETAILS_EXPORT,)
    if manifest.get("controlledAttachVersion") == 1:
        exports += (ATTACH_EXPORT,)
    if manifest.get("startupProcessVersion") == 3:
        exports += (WRITABLE_EXPORT,)
    elif manifest.get("startupProcessVersion") == 2:
        exports += (STORAGE_EXPORT,)
    elif manifest.get("startupProcessVersion") == 1:
        exports += (PROCESS_EXPORT,)
    elif manifest.get("startupModules"):
        exports += (GROUP_EXPORT,)
    return exports


def package(generic, build, output, *, require_pair_diagnostics=False, require_runtime_report=False,
            require_initialization_report=False, require_memory_report=False):
    if not output.is_relative_to((aot.ROOT / "build/title-inspection").resolve()):
        raise ValueError("Keep the private IPA under build/title-inspection")
    manifest = json.loads((build / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != 1 or manifest.get("abiVersion") != 2 or manifest.get("initializationEnabled") is not False:
        raise ValueError("Invalid inspection manifest")
    library = build / "analysis.dylib"
    if aot.digest(library) != manifest.get("librarySHA256"):
        raise ValueError("Unsigned framework digest differs from its manifest")
    exports = inspection_exports(manifest)
    if (require_pair_diagnostics or require_runtime_report or require_initialization_report or require_memory_report) and PAIR_DETAILS_EXPORT not in exports:
        raise ValueError("Prepare a paired framework with the detailed dependency interface")
    if (require_initialization_report or require_memory_report) and not manifest.get("initializationPlan"):
        raise ValueError("Prepare a paired framework with initialization metadata")
    maximum = GROUP_MAX_LIBRARY if any(symbol in exports for symbol in (GROUP_EXPORT, PROCESS_EXPORT, STORAGE_EXPORT, WRITABLE_EXPORT)) else ios.MAX_LIBRARY
    ios.inspect_macho(ios.read_library(library, maximum), expected_install_name=INSTALL_NAME,
                      required_exports=exports, forbid_initializers=True)
    if manifest.get("startupInteropProbe") is True and WRITABLE_EXPORT not in exports:
        raise ValueError("The checked runtime probe requires startup process ABI v3")
    marker = (WRITABLE_EXPORT[1:] if WRITABLE_EXPORT in exports else
              STORAGE_EXPORT[1:] if STORAGE_EXPORT in exports else
              PROCESS_EXPORT[1:] if PROCESS_EXPORT in exports else
              GROUP_EXPORT[1:] if GROUP_EXPORT in exports else
              ATTACH_EXPORT[1:] if ATTACH_EXPORT in exports else
              INITIALIZATION_MEMORY_MARKER if require_memory_report else
              INITIALIZATION_REPORT_MARKER if require_initialization_report else
              RUNTIME_REPORT_MARKER if require_runtime_report else
              (PAIR_DETAILS_EXPORT if require_pair_diagnostics else EXPORTS[0])[1:])
    markers = (marker,)
    if manifest.get("startupInteropProbe") is True:
        markers += (INTEROP_APP_MARKER,)
    if manifest.get("supervisedWorkerProbe") is True:
        markers += (WORKER_APP_MARKER,)
    return ios.package(generic, library, output, executable_name=FRAMEWORK, bundle_suffix="title-inspection",
                       required_exports=exports, provenance=manifest,
                       maximum_library=maximum, required_app_marker=markers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    builder = sub.add_parser("prepare")
    for name in ("pe", "previous", "output"):
        builder.add_argument(name, type=Path)
    builder.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    builder.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    builder.add_argument("--dependency", nargs=2, type=Path, metavar=("DLL", "PRIOR_AOT_DIRECTORY"))
    builder.add_argument("--startup-batch", nargs=2, type=Path, metavar=("TITLE_ROOT", "BATCH_DIRECTORY"))
    builder.add_argument("--include-executable", action="store_true")
    builder.add_argument("--trace-dll", action="append", default=[], metavar="MODULE",
                         help="privately trace a DLL initializer on Windows, stopping at unresolved IAT access")
    packager = sub.add_parser("package")
    for name in ("generic", "build", "output"):
        packager.add_argument(name, type=Path)
    packager.add_argument("--require-pair-diagnostics", action="store_true",
                          help="require the newer generic app that reports both images")
    packager.add_argument("--require-runtime-report", action="store_true",
                          help="require the generic app with the consolidated runtime binding report")
    packager.add_argument("--require-initialization-report", action="store_true",
                          help="require a paired initialization plan and compatible generic app")
    packager.add_argument("--require-memory-report", action="store_true",
                          help="require the generic app with initialization memory diagnostics")
    inventory = sub.add_parser("inventory", help="classify missing imports from a private inspection report")
    inventory.add_argument("baseline", type=Path)
    inventory.add_argument("output", type=Path)
    inventory.add_argument("--upstream", type=Path, default=aot.UPSTREAM)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.pe.resolve(), args.previous.resolve(), args.output.resolve(), args.upstream.resolve(),
                    args.llvm_bin, tuple(path.resolve() for path in args.dependency) if args.dependency else None,
                    tuple(path.resolve() for path in args.startup_batch) if args.startup_batch else None,
                    include_executable=args.include_executable, trace_modules=args.trace_dll)
        elif args.command == "package":
            print(json.dumps(package(args.generic, args.build, args.output.resolve(),
                                     require_pair_diagnostics=args.require_pair_diagnostics,
                                     require_runtime_report=args.require_runtime_report,
                                     require_initialization_report=args.require_initialization_report,
                                     require_memory_report=args.require_memory_report), indent=2))
        else:
            root = (aot.ROOT / "build/title-inspection").resolve()
            output = args.output.resolve()
            if not output.is_relative_to(root) or output == root:
                raise ValueError("Keep the private inventory under build/title-inspection")
            upstream = args.upstream.resolve()
            if ios.run_tool(["git", "-C", upstream, "rev-parse", "HEAD"]).strip() != aot.REVISION:
                raise ValueError("Expected the pinned BareMetalVI-iOS checkout")
            result = inventory_missing(json.loads(args.baseline.read_text(encoding="utf-8")), upstream)
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as file:
                json.dump(result, file, indent=2)
            print(json.dumps({key: value for key, value in result.items() if key != "implementations"}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
        parser.exit(1, f"Title inspection: {error}\n")


if __name__ == "__main__":
    main()
