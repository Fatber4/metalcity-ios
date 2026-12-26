# Synthetic system API

The service implementation in `tools/windows/fixtures/system_test_services.c` provides a bounded 4 KiB guest buffer arena, eight allocation slots and four generation-tagged resource handles. `system_test_services.h` defines the synthetic ABI and status values. These operations are host-side building blocks for the next AOT import integration.

Addresses are offsets within the arena. Each operation validates the complete range against a live allocation before accessing bytes. Copy supports overlapping ranges. A zero-length operation still requires a valid allocation address. Handles encode a slot and generation and are checked for resource type. A slot retires when its generation is exhausted. Resource 1 contains eight deterministic bytes and each open maintains a cursor.

The host-side C checks cover allocation, copy, read bounds, checksum, size, stale handles, wrong types and cleanup. The guest adapter exposes one typed import, `metalcity_system_call(op, a, b, c)`, using Win64 ECX, EDX, R8D and R9D. EAX returns the value or a high-bit error encoding. Operations 1–9 select allocate, free, copy, open, lookup, close, read, size and checksum respectively. An unknown operation returns the synthetic unsupported status.

The guest calls the import ten times and returns checksum 394. Windows compares the original x86-64 caller with the recompiled caller. Eleven additional service rejection checks run in the framework after the guest completes. They exercise invalid addresses, bounds, handles, stale handles, missing resources, exhaustion and unsupported operations. The dispatcher supports a single four-argument signature. It does not expose separate Xbox exports.

## Build and test

From the repository root in PowerShell, with LLVM 21.1.8 installed

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-system-api-test.ps1 -KeepIntermediates
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\package-system-api-test.ps1 -GenericIpa .\build\windows-system-api\MetalCity-generic-unsigned.ipa
```

Run **BareMetalVI AOT Subsystem CI** with its default inputs. Extract the generic IPA from `windows-ios-toolchain` to `build/windows-system-api`. Windows evidence is in `system-api-windows-evidence`. Install `MetalCity-system-api-unsigned.ipa` through SideStore and launch MetalCity from the Home Screen. In **CPU Toolchain**, tap **Run system API bridge test**. Expect checksum 394, ten imports, two allocations released, one handle closed, eight bytes read and copied, and 11/11 host rejection checks. For an issue, include the full Copy log, Actions link, build log, manifest, Mach-O report and packager JSON.

**DEVICE VERIFIED** — The base iPhone 17 passed ABI 1 and resolved both framework exports. The guest made ten calls, transferred eight bytes, matched checksum 394 and released both allocations and its handle. The 11/11 host rejection checks passed. The log reported 16.615 ms for framework loading, 0.156 ms for guest execution, 26.3 MB footprint before and after, and 3.27 GB process headroom.

Each run clears its bounded service state. A separate typed import reuses its guest arena and handle table for read-only file requests. Actual Xbox exports, page protection, asynchronous I/O and GDK identity services remain future work. [Guest file I/O](GUEST_FILE_IO.md)

The [title HLE adapters](REAL_TITLE_COMPATIBILITY.md#hle-integration) reuse the paired inspector's RT_MULTI image and typed import tables. Thread identity and last error share one scoped guest TEB per diagnostic session. The process pseudo handle needs no entry in the SSD bridge's owned handle table.

## Research and reuse

The pinned BareMetalVI-iOS revision is `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, licensed GPL-3.0-or-later. Its `crates/baremetal-recomp/src/rt_host.c::rt_dispatch` and `import_call` provide the Win64 dispatch model. MetalCity's ABI v3 bridge already owns module mappings and validates call frames.

`crates/baremetal-hle/src/host_posix.rs::VirtualAlloc`, `VirtualFree`, `handle_get`, `new_handle` and `CloseHandle` demonstrate allocation and handle ownership. The POSIX implementation uses host addresses and platform memory operations. The synthetic arena uses bounded offsets and generation-tagged handles instead. No upstream implementation was copied.

Microsoft documents page-based reservation and release in [VirtualAlloc](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc) and [VirtualFree](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfree). [ReadFile](https://learn.microsoft.com/en-us/windows/win32/api/FileAPI/nf-fileapi-readfile) supports synchronous and asynchronous I/O. [XUserDuplicateHandle](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/system/xuser/functions/xuserduplicatehandle) describes a distinct GDK user handle with its own lifetime. These public interfaces inform ownership checks. The synthetic status codes and signatures are MetalCity-specific and do not establish Xbox ABI compatibility.


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](GUEST_LARGE_FILE_STREAMING.md)


The Xbox system-library fixture exercises three named Kernel32 timing APIs with the pinned BareMetalVI-iOS recompiler. [Named system library imports](XBOX_SYSTEM_LIBRARIES.md)
