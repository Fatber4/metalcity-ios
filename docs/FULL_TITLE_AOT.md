# Full-title AOT preparation

The Windows batch builder reads authorized local PE files and produces an inspection package for MetalCity iOS 0.4.18 or later. It discovers modules recursively, starts with the paired DLLs and CRT dependencies, and attempts the selected executable after the DLLs. Each library links against the same pinned `librt.dylib`. The app can validate the installed ARM64 headers and compare the original PEs against their recorded hashes directly on the external SSD.

**DEVICE VERIFIED** — The 0.4.18 build (95) passed iPhoneOS ARM64 header checks for 16 title modules and the shared runtime on iPhone 17. The recorded test covered the installed package preflight. The log did not include an SSD identity result.

**LOCALLY VALIDATED** — Windows linked and packaged all 18 inventoried modules and the shared runtime, with 682,428,536 unsigned native bytes. The archive passed CRC, Mach-O and packaged binary digest checks. All 18 original PE identities matched on Windows. The 0.4.23 combined diagnostic requires its matching generic build.

- The graphics core lifted 11,889 functions with zero stubs and linked as a 69,384,808-byte ARM64 library. Lifting took 2.0 seconds, compilation took 58.2 seconds wall time for eight objects, and linking took 0.12 seconds. Static analysis still reports 85 indirect jumps without recovered tables.
- The main executable lifted 440,610 functions with zero stubs and linked as a 533,548,400-byte ARM64 library using `-Oz`. The final resumed compile took 19.5 minutes wall time with six workers, including validation and reuse of earlier objects. Total compiler worker time across receipts was 4.13 hours. Linking took 3.88 seconds. The highest compiler-process peak working set recorded in the instrumented receipts was 3,670,913,024 bytes.

## What the status means

| Report | Evidence |
|---|---|
| Discovered | The PE inventory identified a local x86-64 module. |
| Lifted | The pinned lifter generated C and reported its function and stub counts. |
| Compiled | Clang produced all expected ARM64 objects. |
| Linked | The native linker resolved dependencies and the Mach-O parser checked platform, exports, install name and the shared runtime dependency. |
| Packaged | The unsigned IPA contains the linked, stub-free module and passed CRC and digest checks. |
| Ready for inspection | The app checked the installed iPhoneOS ARM64 headers. The optional SSD check compares original PE identities. |
| Runtime and startup readiness | Real registration, runtime bindings, DLL attach and entry-point execution remain pending for the full set. |

The private report counts import slots and unique DLL-symbol pairs separately. A local named or ordinal export and its forwarder chain are static candidates. An existing bounded provider or an upstream symbol match is recorded separately from an actual binding. The ordinary-import graph derives a tentative dependency-first attach order and reports cycles, TLS, delay imports, exception metadata and reachable PE image bytes. The image total is a lower bound. It excludes stacks, runtime structures, code residency, GPU resources and asset caches. The device report compares that lower bound and the launcher reserve to measured process headroom.

## Reused upstream components

The pinned BareMetalVI-iOS main revision is `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. The public builder branch at `8fae463987308694404b700b709eaab1ffd088b1` has identical trees or files for the inspected lifter, iOS packager, loader, HLE, platform, runtime and boot paths. The original BareMetalVI repository remains a reference. There is no demonstrated gain from changing the current pin. [Pinned iOS fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [Builder branch](https://github.com/Zapre/BareMetalVI-iOS/tree/8fae463987308694404b700b709eaab1ffd088b1) · [Original BareMetalVI](https://github.com/BareMetalVI/BareMetalVI)

| Upstream source | Integration |
|---|---|
| `tools/lift-win/lift_win.py`, `rebuild.py`, `check/lift_check.rs` | Reuse the `lift-split` compiler, generated `rt_unit` records, SDK-free sysroot, system link interfaces and shared-library build layout. MetalCity uses per-input hashes and atomic per-unit build receipts so it can resume and isolate failures. It lifts the original input with the optional title patches disabled. |
| `crates/baremetal-recomp/src/rt_host.c`, `baremetal-rt/src/lib.rs::attach_unit` | Use the complete `RT_MULTI` host once. Each module has its own `rt_unit` and an explicit `@rpath/librt.dylib` dependency. The future host can pass the private manifest's actual library locations to `attach_unit`. |
| `baremetal-loader/src/native/{image,dll,run}.rs`, `baremetal-platform` | Reuse candidates for rebasing and mapping, recursive DLL mapping and attach, stacks and synchronization. MetalCity still needs a session boundary that owns these resources and can release them after a guest stop. |
| `baremetal-hle/src/{launch,runtime,registry}.rs`, `apps/baremetal-ios/src/{boot,lift}.rs` | Upstream composes mapping, import fallback, title mounts, configuration and a guest thread. Its launch path permits stubbed imports and assumes its own application data layout. MetalCity's inspected HLE providers remain gated while a compatible session layer is developed. |
| `tools/ios/package`, `docs/ios.md` | The fork reports 18 libraries at 561 MiB for one tuned build. That result uses its lift configuration. MetalCity keeps the generic IPA independent and adds checked native code locally before signing. |

The pinned source and generated runtime are GPL-3.0-or-later. Preserve upstream copyright and source information. Keep original PEs, generated title code and libraries, build reports and private IPAs local. CI runs the batch only against project-owned synthetic PE fixtures.

The [source patch](../tools/windows/patches/baremetalvi-switch-tables.patch) extends the pinned decoder's existing switch-table analysis. It follows proven direct edges through MSVC range guards, excludes the bounded byte-remap tables from instruction discovery, and passes table data ranges across chained function parts. It also lowers legacy `ROUNDSS` and `ROUNDSD` with explicit direction and suppressed precision exceptions through the existing rounding helpers, preserving the destination's upper lanes. Guest MXCSR state, other rounding encodings and live GPU execution remain outside this repair. The Windows fixture compares guarded switch and scalar outputs against native x64 execution.

The iOS fork's public main and builder refs still point to the revisions above. The inspected original BareMetalVI revision retains the linear switch-index pass, a raw formatter `VaList` and fatal paths in its exception dispatcher. MetalCity keeps the existing pin for this milestone. [Original BareMetalVI source at the reviewed revision](https://github.com/BareMetalVI/BareMetalVI/tree/cbf1ea055c0b4e7ab1ff295371aeb97364271fcb)

## Build on Windows

Open an x64 Visual Studio Developer PowerShell with a Windows SDK and use LLVM 21.1.8 and Rust 1.98.1. Supply the actual authorized title directory and the relative path of its main EXE.

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:METALCITY_AOT_UPSTREAM = (Resolve-Path .\.external\research\BareMetalVI-iOS).Path
$title = 'E:\YourAuthorizedTitleFolder'
$work = '.\build\title-full\local'
python .\tools\windows\title_batch.py build $title $work --entry 'game_scarlett_master.exe' --jobs 4 --optimization z
```

`--optimization z` asks Clang to optimize for size. The unoptimized inspection pass exceeded the 1 GiB per-library packaging limit before completing the main module. Build configurations use separate native-code caches. Lower `--jobs` if concurrent clang processes strain RAM. For lift coverage alone, use `--lift-only` with a separate output directory so its report remains separate from the linked build. Use the same tool versions and build command after an interruption. Every completed object is checked against its source and header hashes and its own output digest before reuse. A failed module yields a nonzero exit after the remaining eligible modules have been attempted. Review `batch-report.json`, the inventory directory and the per-module logs under the same output root.

For an existing batch, reuse the recorded main lift and repair the graphics DLL independently. The offline recompilation checks the generated files, the recorded compiler configuration and the previously linked runtime before accepting cached inputs. The repair rechecks the original PE hash and uses a separate patched checkout. It writes one atomic receipt tied to the same runtime hash. Packaging verifies the repaired library against this receipt and retains the other linked modules.

```powershell
python .\tools\windows\title_batch.py recompile-cached $work --module 'game_scarlett_master.exe' --optimization z --jobs 5 --tool-timeout 2400
python .\tools\windows\title_batch.py repair-module $title $work --module 'D3D12\D3D12Core.dll' --optimization 0 --jobs 2
```

Compiler reports distinguish elapsed compile time from the sum of worker durations, which includes durations from reused objects. Windows schedules fewer workers when available memory drops and records available RAM and per-process peak working set when available.

## Package and run a single device preflight

After publication, run **BareMetalVI AOT Subsystem CI** on the milestone branch with default inputs. Download **windows-ios-toolchain** and confirm the build metadata matches the source commit. Extract `MetalCity-generic-unsigned.ipa` to `build/generic-full-title-0.4.23`.

```powershell
$generic = '.\build\generic-full-title-0.4.23\MetalCity-generic-unsigned.ipa'
$work = '.\build\title-full\local'
$ipa = '.\build\title-full\MetalCity-full-title-preflight-0.4.23-unsigned.ipa'
python .\tools\windows\title_batch.py package $generic $work $ipa
if ($LASTEXITCODE -ne 0) { throw 'Private full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
```

For a combined run with the existing paired and synthetic boundary diagnostics, first produce the local paired IPA using the [controlled initialization procedure](CONTROLLED_DLL_INITIALIZATION.md) with the same generic app and the run's **title-boundary-windows-evidence** artifact. Use that unsigned paired IPA as the `$generic` input above. All real runtime bundles and the final IPA stay private.

1. Sign the app and nested native code, then install the combined IPA. Record the device, iOS version, app build, signing and launch method. Flat dylib handling through the selected signer is part of this test.
2. Connect the SSD. Open **Diagnostics → CPU and System APIs → Check preparation against SSD executables** and select the title root. This checks packaged headers and reads original PE files in bounded chunks. No assets are copied. For an app-only package check, tap **Check full-title AOT preparation** instead.
3. Expect the module and entry status, import counts, tentative attach order, original PE match count and sampled memory. Runtime execution should remain pending. Run the existing controlled initialization diagnostic if the combined IPA includes its two frameworks.
4. Return the complete preflight log, app build, signing method, headroom and the name of any mismatched or missing module. Keep title-specific report files and the IPA local.

## Remaining runtime integration

### Shared events and guarded DLL traces (0.4.34)

The process now owns a bounded table of unnamed Win32 events. The adapter implements manual and auto reset, signal and reset, zero and bounded timeouts, waiter pinning, and closure through the shared handle entry point. Alertable waits, names, and security attributes remain outside this adapter. Windows reference tests exercise shared visibility, a waiter on another host thread, and stale handle rejection. The synthetic guest workers still own their thread handles. Commercial thread creation needs shared CRT, file and heap state, plus loader-serialized notifications and module lifetime management. [Pinned Win32 event and worker implementation](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix.rs)

`_crt_at_quick_exit` registers checked guest callbacks in a separate process list. `quick_exit` drains that list in reverse order, then terminates within the execution boundary. A lifted fixture covers normal drain, isolation from ordinary on-exit handlers, and interrupted drain. Cleanup clears both lists after exhaustion or a guest stop. HTTP's `wcstombs` uses the existing checked C-locale adapter. [Pinned UCRT lifecycle](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/runtime.rs)

`__acrt_iob_func` now returns stable, opaque guest stream tokens for standard input, output, and error. The headless input stream returns EOF. Output uses the bounded private scratch backend and opens its host file on the first write flush. The stream tests cover token identity, EOF, buffered output, closure, and handle balance. [Pinned standard streams](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/stdio.rs)

The C-locale group adds recursive, guest-thread-owned locking, `setlocale` for the supported C aliases, Win64 `lconv`, and the default character table, category names, and codepage queries. The guest receives read-only access to the returned data. Windows reference tests compare the complete 257-entry classification table and the codepage results with UCRT. The provider keeps the checked C locale for conversion and formatting. Per-thread locale selection and regional locale data remain pending. [Pinned C-locale implementation](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/string.rs)

The private executable inspection confirmed that all 256 initial indices for each allocator wrapper point to one descriptor per wrapper. The descriptors lead through executable thunks to the `XMemAllocDefault` and `XMemFreeDefault` IAT slots, which already have checked providers. The wrappers also read mutable heap state and can follow redirected descriptors. The initial table and default provider behavior establish a concrete path for a future guarded ownership test. Wrapper execution, live heap ownership, and cross-module frees remain gated. [Pinned XMem hooks and defaults](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs)

| Reachable module | Windows IAT | Strict startup result |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 47/60 | Incomplete imports, including `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 124/187 | Incomplete imports, including `_beginthreadex` |
| XboxBvhBuilder | 57/57 | Dependency on MSVCP140 |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 155/198 | Incomplete imports |
| Main executable | 343/587 | Incomplete imports and partial checked code coverage |

**LOCALLY VALIDATED** — Both strict Windows runs bound 823/1,186 imports, registered 8/8 images, verified 598,282 executable relocations, installed three static TLS blocks, and left zero live runtime allocations or slots. The three eligible DLLs each attached and detached successfully. The executable has 41 checked functions. The Windows sessions took 31.5 ms and 26.6 ms and peaked at 258.7 MiB. All 67 Windows tests passed.

The opt-in Windows trace runs one DLL dependency closure in a fresh host process. It stops before any read or write touches an unresolved IAT slot. Bink's real attach and detach both returned 1, taking 71.4 and 16.7 microseconds. The trace called nine imports during attach and two during detach. MSVCP140 passed the standard stream and locale calls before stopping at `_get_stream_buffer_pointers` after 27 import calls and 401 checkpoints. XboxBvhBuilder and libHttpClient stayed behind that dependency. All four traces cleaned up with zero recorded allocations or slots. Real TLS callbacks and main executable entry ran zero times across both diagnostic modes. The combined iPhone diagnostic retains strict startup gates, including the unresolved Bink imports. [0.4.34 combined test and packaging guide](CONTROLLED_DLL_INITIALIZATION.md#combined-startup-diagnostic-0434)

A Windows UCRT reference returned three distinct field addresses for each standard stream from `_get_stream_buffer_pointers`. The pinned upstream implementation returns null for those fields. A compatible adapter needs to expose checked guest-owned buffer state and share its lifetime and updates with the CRT stream operations. [Pinned stream buffer behavior](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/stdio.rs)

### Worker teardown and module lifetime (0.4.33)

The lifted worker fixture exercises `ResumeThread`, `WaitForSingleObject`, `GetExitCodeThread`, and `CloseHandle` through the same guest ABI used by its startup and exit imports. It checks timeout, rejection of a closed handle, and an image pin that survives closing a parked worker's handle. Normal worker exit calls the synthetic DLL's TLS callback and `DllMain` in attach order and reverses the order on detach. The FLS destructor then runs on the exiting guest thread before completion is published. Cancellation and exhausted guest budgets discard that worker's FLS context and still join the host thread. Commercial thread creation remains gated while shared file, heap and handle services lack a concurrent execution contract and the loader lacks a real worker notification policy. [Pinned thread notices](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-loader/src/native/run.rs) · [Pinned FLS drain](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/system.rs)

The prepared-module bridge adds `LoadLibraryW`, `LoadLibraryExA`, `GetModuleHandleExW`, and `FreeLibrary`. It validates module names or registered addresses and balances explicit loader references while the session retains its mappings. The headless `_wassert` adapter uses the existing checked CRT abort path. A lifted test verifies it returns status 3 to the supervisor. The HTTP library's runtime API-set import for `strerror` uses the existing thread-local C-locale adapter. [Pinned module bridge](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/kernel.rs) · [Pinned UCRT assertion](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/runtime.rs)

The original executable confirms that both XMem wrappers use an allocation-attribute field to select a descriptor before loading the first indirect target from the guest stack. The checked slice covers both wrappers and all 37 of their direct callees. Sixteen functions in this set use dynamic dispatch. General XMem allocation and release remain gated until a checked trace establishes the initialized targets and title heap ownership. The default allocator's alignment and invalid-pointer checks run in the synthetic tests. XboxBvhBuilder still depends on MSVCP140 and both VCRuntime DLLs. Its TLS and attach can run after that dependency chain is ready. [Pinned XMem allocator](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs)

| Reachable module | Windows IAT | Lifecycle or first startup gate |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 46/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 113/187 | `_beginthreadex` |
| XboxBvhBuilder | 57/57 | Dependency on MSVCP140 |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 151/198 | `_crt_at_quick_exit` |
| Main executable | 336/587 | `CreateThread` and partial checked code coverage |

**LOCALLY VALIDATED** — Both Windows runs bound 800/1,186 slots, registered eight images, verified 598,282 executable relocations, installed three static TLS blocks, and left zero live allocations or slots. The three eligible DLLs each returned 1 for attach and detach. Real TLS callbacks and executable entry ran zero times. The final slice contains 41 checked executable functions. The Windows sessions took 31.6 ms and 28.2 ms and peaked at 258.5 MiB. All 67 Windows tests passed.

[Combined diagnostic guide](CONTROLLED_DLL_INITIALIZATION.md#combined-worker-teardown-diagnostic-0433)

### Supervised workers and CRT services (0.4.32)

The first 0.4.32 CI run failed in two synthetic packaging tests because their mock generic apps omitted the required worker marker. The fixtures now include that marker. Packaging tests continue to reject an app without it. The earlier 67-test local result preceded the final marker requirement and did not verify those fixtures against that requirement.

The paired diagnostic now needs a worker-aware generic app. Its lifted synthetic PE exercises the Win64 calling conventions for `CreateThread`, `_beginthreadex` and `_endthreadex`. Host workers have separate checked stacks, TEBs, static TLS, CRT state and execution limits. The supervisor validates startup addresses and the thread-ID output, owns the handle slots, and retires a slot only after closing its handle and joining the worker. Tests start two workers with overlapping lifetimes and cover suspension, timed wait, return and exit codes, TLS notifications, invalid startup addresses, budget exhaustion, active cancellation and closing a parked worker before shutdown. The supervisor joins every worker before releasing image backing.

The design follows the pinned `spawn_title_thread_with_qos`, the Win32 thread handle and the UCRT wrapper. The diagnostic uses project-owned lifted routines with known blocking behavior. Commercial calls remain unbound until the shared process has synchronized handle and heap registries, FLS teardown, a loader-lock policy and dependency-ordered thread notifications for real DLLs. The synthetic TLS fixture sends reasons 2 and 3. It does not execute commercial TLS callbacks. [Pinned loader worker lifecycle](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-loader/src/native/run.rs) · [Pinned thread handles](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix.rs) · [Pinned CRT worker wrapper](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/runtime.rs)

The CRT group adds `wcstombs`, `mbstowcs`, `btowc`, `wctob`, `strerror` and seven math functions. The conversion adapters use the Windows C locale's single-byte rules and check guest input, output and truncation. The error strings use reusable thread-local guest storage. The math adapters deliver Win64 XMM results and bounded exponent output and set guest errno on tested domain and range conditions. Windows UCRT differential tests cover non-ASCII conversion, invalid wide units, error messages, signed zero, nonfinite results, overflow and subnormal input. Locale switching, general stream buffering, network services and thread-pool callbacks are separate dependencies. Scratch writes continue to use app-owned storage. [Pinned UCRT conversion](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/convert.rs) · [Pinned UCRT error text](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/string.rs) · [Pinned UCRT math](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/math.rs)

The executable's checked slice grew from 10 to 31 functions. The XMem portion includes both wrappers and 26 direct callees. Seven direct targets remain beyond the bounded frontier, and nine checked hook-path functions use dynamic dispatch. The first pair of indirect calls load targets from descriptors built on the guest stack by helper calls. The initial PE and the rebased export table identify the wrappers, while the initialized descriptors and title heap ownership require runtime evidence. Default XMem behavior and ownership remain covered by the existing synthetic tests. General `XMemAlloc` and `XMemFree` stay gated, so Bink2Scarlett still cannot attach. [Pinned XMem hooks and allocator](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs)

| Reachable module | Windows IAT | Lifecycle or first startup gate |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 46/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 111/187 | `_beginthreadex` |
| XboxBvhBuilder | 57/57 | Dependency on MSVCP140 |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 146/198 | `_wassert` |
| Main executable | 333/587 | `CreateThread` and partial checked code coverage |

**LOCALLY VALIDATED** — Both Windows sessions bound 790/1,186 ordinary imports with 396 unresolved slots across 345 distinct provider and symbol pairs. Both registered eight images, verified 598,282 executable relocations, installed three static TLS blocks, passed the storage and checked runtime probes, and finished with zero live allocations or runtime slots. The three eligible DLLs each returned 1 for attach and detach. No additional real initializer, real TLS callback, or executable entry ran. The runs took 34.1 ms and 27.6 ms. Windows working set after teardown was about 139.9 MiB and the maximum measured peak was 258.5 MiB. All 67 Windows tests passed.

[Combined diagnostic guide](CONTROLLED_DLL_INITIALIZATION.md#combined-supervised-worker-and-crt-diagnostic-0432)

### Shared synchronization and CRT services (0.4.31)

The shared runtime adds exclusive SRW locks, critical-section try-acquire, and condition waits over both lock types. It tracks ownership by guest TEB and keeps the waiter registry in host memory. A condition wait releases the lock, waits for a wake or timeout, and reacquires the lock before returning. Critical-section waits require a single acquisition. Shared SRW mode remains unsupported. A wait or reacquisition that exceeds the diagnostic budget stops through the existing execution boundary. Two concurrent Windows test callers verify wake, reacquisition, finite timeout and cleanup. [Pinned synchronization implementation](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/sync.rs)

The thread-local CRT context now handles narrow and wide secure tokenization and checked integer conversion. The adapters preserve Windows integer widths, end pointers and overflow errno. Tests compare decimal, hexadecimal, octal, no-conversion and overflow cases against Windows UCRT. The runtime also checks narrow and UTF-16 debug strings before sending them to the host diagnostic sink. It uses exact Kernel32 aliases for already supported Win64 contracts. [Pinned UCRT conversion](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/convert.rs) · [Pinned UCRT tokenization](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/string.rs) · [Pinned debug services](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/kernel.rs)

| Reachable module | Windows IAT | Lifecycle or first startup gate |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 46/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 104/187 | `_beginthreadex` |
| XboxBvhBuilder | 57/57 | Dependency on MSVCP140 |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 143/198 | `wcstombs` |
| Main executable | 328/587 | `CreateThread` and partial checked code coverage |

XboxBvhBuilder depends on MSVCP140 and both VCRuntime DLLs. Its graphics entry remains gated by that dependency chain. The remaining executable graphics calls need D3D12 device and queue lifetimes, descriptors and GPU page mapping. The upstream D3D12.X shim assumes its own GPU and XMem providers. The existing root-signature adapter covers a smaller interface.

The upstream `modules/xmem.rs::hooks`, `XMemAlloc` and `XMemFree` dispatch through the executable's allocator table. The mapped hook wrappers have checked entries. Both wrappers reach further indirect calls through slots whose initialized owners and targets are unverified. Allocator readiness requires observing the title heap setup and checking those targets and the ownership of a real allocate/free pair. The existing guest heap remains the owner of the default XMem allocations. [Pinned XMem hook implementation](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs)

The upstream `CreateThread` and `_beginthreadex` share a worker factory. The factory gives each worker a TEB and static TLS, delivers DLL thread notifications, runs FLS cleanup and signals a reference-counted handle. MetalCity's synthetic checks cover thread-local CRT state and shared locks. Binding guest worker creation requires a separate checked execution scope for each worker, a synchronized process registry, and bounded cancellation and join before image teardown. MSVCP140 also needs thread-pool, locale and stream behavior. libHttpClient.GDK still needs multibyte conversion, other CRT behavior and a network service bridge. [Pinned thread lifecycle](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-loader/src/native/run.rs) · [Pinned Win32 system services](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix.rs)

**LOCALLY VALIDATED** — Two Windows sessions bound 775/1,186 ordinary imports, verified eight images and 598,282 executable relocations, passed the storage and checked runtime probes, and finished with zero live allocations or slots. Both installed three static TLS blocks. The same three DLLs returned 1 for attach and detach. Real TLS callbacks and executable entry ran zero times. The 411 unresolved slots represent 354 distinct provider and symbol pairs. Both Windows runs took 35.9 ms and 27.4 ms respectively. The maximum measured Windows working set was 258.5 MiB. All 66 Windows tests passed.

[Combined diagnostic guide](CONTROLLED_DLL_INITIALIZATION.md#combined-synchronization-and-crt-diagnostic-0431)

### Checked formatting, graphics and XMem services (0.4.30)

The checked CRT reuses the pinned UCRT formatting engine with validated Win64 argument slots, bounded guest strings and private output buffers. It adds narrow and wide buffer formatting, secure truncation limits, narrow scratch-stream formatting and secure narrow and wide string operations. Windows UCRT measurements established the legacy option precedence and truncation codes. Narrow formatted writes use the private scratch service. Locale overrides, unsupported format options, write-count specifiers, scanning, wide stream formatting and standard streams remain outside this subset.

The guest graphics adapter produces the pinned upstream fallback's raw RTS0 payload for root-signature versions 1.0 and 1.1. It validates guest parameter, range and sampler storage, then exposes a read-only guest `ID3DBlob` with checked dispatch tokens, reference counting and an optional diagnostic error blob. Tests compared both payload versions against the RTS0 chunk emitted by the Windows D3D12 serializer. This covers the upstream fallback payload. Direct3D device creation, the Windows DXBC container API contract and game graphics execution remain separate work. [Microsoft serializer contract](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/nf-d3d12-d3d12serializeversionedrootsignature) · [Pinned fallback serializer](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-gpu/src/rootser.rs)

The memory adapter answers `XMemVirtualQuery` from the guest registry's stack, heap and mapped PE regions. It uses the pinned XMem information layout and reports logical guest ranges. It rejects untracked addresses and omits GPU mappings and host address-space information. The loader also verifies the two rebased allocator-hook pointers against checked dispatch entries. The 10 checked executable functions include two allocator wrappers and five callees. Four further direct targets and two indirect-dispatch functions remain on those hook paths. The two indirect calls read function pointers from guest memory. Their targets and the required title heap state still need verification before `XMemAlloc` or `XMemFree` can be called. [Pinned XMem services](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem_posix.rs)

| Upstream subsystem | Reuse decision |
| --- | --- |
| POSIX UCRT formatting and strings | Port the bounded engine and buffer delivery rules. Use Windows reference results for behavior that differs from the fallback. |
| Graphics root serializer | Adapt its RTS0 format and blob lifetime. Use guest dispatch tokens and validated guest addresses for the interface. |
| Loader, registry and XMem hooks | Reuse the pinned RT_MULTI dispatch and verify the live rebased table. Keep calls gated until the title heap and indirect targets are ready. |
| Worker thread lifecycle | Reuse the TEB and TLS design. MetalCity now keeps active TEB and CRT context pointers thread-local, with a concurrent host fixture for errno isolation. Worker creation still needs owned handles, static TLS notifications, independent checked execution scopes and rollback that joins workers before unmapping shared images. |

The BareMetalVI-iOS public head still matched the pinned revision. The reviewed serializer and buffer-delivery code also matched the original BareMetalVI revision `fd67e105`. Its thread entry uses the same unsupervised spawn pattern for this purpose. The iOS fork adds priority and profiling integration. The pin stays at `e704259a`. [Original BareMetalVI](https://github.com/BareMetalVI/BareMetalVI) · [BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS)

| Reachable module | Windows IAT | Lifecycle or first unresolved import |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 41/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 93/187 | `_beginthreadex` |
| XboxBvhBuilder | 49/57 | `OutputDebugStringW` |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 110/198 | `wcstok_s` |
| Main executable | 315/587 | `CreateThread` |

**LOCALLY VALIDATED — 0.4.30.** Two Windows sessions bound 705/1,186 ordinary imports, verified 8/8 images and 598,282 executable relocations, passed both storage probes and four checked runtime probes, and finished with zero live guest allocations or slots. Both preserved the same three DLL lifecycles and three static TLS blocks. The executable entry remained gated and no real TLS callbacks ran. The 481 unresolved slots represent 409 distinct provider and symbol pairs. All 66 Windows tests passed.

The Windows runs took 34.3 ms and 26.5 ms. Peak working set was approximately 258.3 MiB, down from 320.3 MiB in the 0.4.29 Windows run. The zero-initialized backing leaves PE gaps and unused BSS untouched before mapping. The input executable, guest mappings, stack and heap budgets remain separate. The iPhone app continues sampling process footprint around the diagnostic. Device memory impact is pending 0.4.30 results. [Combined diagnostic guide](CONTROLLED_DLL_INITIALIZATION.md#combined-runtime-services-diagnostic-0430)

### Private CRT scratch and checked allocator preparation (0.4.29)

The shared runtime supports binary create and truncate, buffered writes, flush, seek and reopen on the guest `T:\` drive. The iOS host translates guest names to local filenames inside a temporary directory owned by one combined diagnostic. The SSD remains read-only. Scratch storage supports up to eight named files per session, including the probe, 16 MiB per file and an 8 MiB cumulative guest write budget. File positions remain 64-bit. Writes beyond the quota or outside the scratch drive fail. Text streams, append and update modes, persistent output, and standard CRT streams remain unsupported. The device diagnostic checks scratch writes and Win32 and CRT SSD reads as separate stages.

The CRT adapters add checked invalid-parameter dispatch, guest termination for the fatal path, thread-local errno access and bounded on-exit table registration. Current-thread pseudo-handles, priority state and checked stack limits are available on the supervised thread. These services adapt the pinned BareMetalVI-iOS POSIX CRT and thread interfaces to the existing guest boundary. Windows process scheduling, worker threads and the title's process entry remain outside the scope of the attached path. [Pinned UCRT runtime](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/runtime.rs) · [Pinned thread interfaces](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/system.rs)

| Reachable module | Windows IAT | Lifecycle or first unresolved import |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 41/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 92/187 | `_beginthreadex` |
| XboxBvhBuilder | 45/57 | `D3D12SerializeVersionedRootSignature` |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 107/198 | `__stdio_common_vsprintf` |
| Main executable | 306/587 | `CreateThread` |

The runtime binds 688/1,186 ordinary imports, leaving 498 slots across 421 distinct provider and symbol pairs. The checked slice contains seven of 440,610 lifted executable functions, including both XMem hook wrappers and their two direct callees. The allocator subset has two functions with indirect dispatch and three further direct targets outside the slice. XMem binding requires verified dynamic targets and title heap initialization. Worker-thread startup needs its own stack, TEB, TLS and execution scope before any thread creation adapter can be bound.

BareMetalVI-iOS `root.rs::serialize_versioned` delegates to `rootser.rs::serialize_to`, which serializes root-signature versions 1.0 and 1.1 and owns a native blob. The checked guest adapter still needs validation for nested parameters, ranges and samplers, plus guest-dispatchable `QueryInterface`, `AddRef`, `Release`, `GetBufferPointer` and `GetBufferSize` methods with separately owned guest-readable blob bytes. [Pinned root serializer and blob methods](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-gpu/src/rootser.rs)

**LOCALLY VALIDATED — 0.4.29.** All 66 Windows tests passed. The two private runs verified both storage probes, 8/8 registered images, 598,282 executable relocations, three DLL lifecycles and zero live guest allocations or slots. They took 47.9 ms and 46.1 ms, and the Windows process peaked at about 320.3 MiB working set. Three static TLS blocks were installed. No real TLS callbacks or executable entry ran. The Swift scratch-storage tests are configured for the simulator job, and device results for 0.4.29 are pending. [Combined diagnostic and packaging](CONTROLLED_DLL_INITIALIZATION.md#combined-scratch-and-allocator-diagnostic-0429)

### Shared CRT and process services (0.4.28)

**DEVICE VERIFIED — 0.4.27.** The iPhone 17 combined diagnostic registered 8/8 reachable images, checked 598,282 executable DIR64 relocations, bound 620/1,186 ordinary imports and installed three static TLS blocks. VCRuntime140, VCRuntime140_1 and the FidelityFX loader returned 1 on attach and detach. No real TLS callbacks or executable entry ran. The session finished with zero live guest allocations or slots. The combined run took 159.142 ms. Its peak sampled footprint was 778.8 MB and minimum sampled headroom was 5.24 GB.

The Windows runtime now adapts the binary stream and positioning behavior from BareMetalVI-iOS `host_posix/ucrt/stdio.rs` to the authorized SSD handle table. Win32 handles, CRT stream tokens and CRT descriptors have separate types and share the same eight-slot budget. The CRT provider supports checked binary opens, synchronous reads, 64-bit seek and position reporting, EOF and error state, close and session cleanup. The probe opens the executable with Win32 and CRT, compares its header and tail against verified input bytes and excludes the probe calls from the guest I/O counters. Text mode, writes, standard streams, caller buffers and broader file-sharing modes remain unsupported. [Pinned CRT stdio](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/stdio.rs) · [Microsoft CRT seek behavior](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/fseek-fseeki64)

The heap adapter shares one new-handler and allocation mode across the guest process. It passes allocation sizes to checked guest callbacks, uses the active guest thread's errno, limits callback retries and releases state on teardown. The pinned upstream heap tracks the mode and returns a default result for `_callnewh`. MetalCity implements registration and checked callback dispatch. The priority boost adapter validates the guest process pseudo-handle and stores a queryable guest setting. iOS scheduling stays unchanged. [Pinned CRT heap](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/host_posix/ucrt/heap.rs) · [Microsoft new-handler behavior](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/set-new-handler) · [Microsoft priority boost behavior](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocesspriorityboost)

| Reachable module | Windows IAT | Lifecycle or first static gap |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 38/60 | `XMemFree` |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 86/187 | `_invalid_parameter_noinfo_noreturn` |
| XboxBvhBuilder | 43/57 | `D3D12SerializeVersionedRootSignature` |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 101/198 | `fwrite` |
| Main executable | 294/587 | `CreateThread` |

**LOCALLY VALIDATED — 0.4.28.** All 66 Windows tests passed, including CRT ownership, error indicators, checked allocation callbacks and a native Win64 UCRT comparison for 64-bit positioning. Two private Windows sessions passed the Win32 and CRT SSD probe, bound 659/1,186 slots and finished with zero live allocations or slots. Both preserved the same three DLL lifecycles. The sessions took 49.3 ms and 50.1 ms, and the process peak working set was about 319.5 MiB. No real TLS callbacks ran. The executable entry stayed gated. A total of 527 unresolved slots represent 437 distinct provider and symbol pairs.

**DEVICE VERIFIED — reported 0.4.28 iPhone 17 run.** The Win32 and CRT binary SSD stream probe passed, and the 659/1,186 live bindings matched the Windows plan. The main executable mapped with 598,282 relocations and 294/587 bindings. Three TLS blocks were installed, and no real TLS callbacks ran. VCRuntime140, VCRuntime140_1 and the FidelityFX loader returned 1 on attach and detach. Cleanup reported zero live guest allocations and slots. The executable entry stayed gated. The excerpt does not contain the build banner, signing method, SSD identity totals or a second run.

The reported combined diagnostic took 154.334 ms. The outer sampler began at 228.6 MB, observed a 498.5 MB peak and recorded at least 5.51 GB headroom. The 0.4.27 run began at 470.9 MB and peaked at 778.8 MB. The lower starting footprint makes these runs unsuitable for attributing the peak difference to the chunk autorelease change alone. The excerpt omits the dedicated SSD identity footprint line. The final footprint sample remained at 498.5 MB after temporary resource release, even though guest allocation and slot counts reached zero.

The private executable audit found two allocation-hook targets outside the checked slice. Each wrapper leads to another direct target. The upstream `modules/xmem.rs` routes general allocation and release through that table. Using the default CPU heap in its place could mismatch the title's allocation ownership. The upstream `baremetal-gpu/src/rootser.rs` serializer returns an `ID3DBlob` with native methods. Integration requires guest pointer and count validation, a guest-callable blob interface and lifetime tracking. Both groups remain unbound. The executable has three checked roots and four direct targets outside the slice. The main entry and TLS callbacks stay gated. [Pinned XMem](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs) · [Pinned root serializer](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-gpu/src/rootser.rs)

The 0.4.28 app reports the footprint before and after the SSD identity pass, the retained executable input size and the planned guest image backing. The observed title has a 120,181,760-byte executable input and 187,953,152 bytes of guest image backing across the reachable graph. These are byte counts. The 0.4.27 device trace cannot attribute the full 778.8 MB footprint to individual allocations or mappings. A per-chunk autorelease pool bounds the lifetime of temporary objects from the identity reads. The verified executable copy remains available through the memory-checked mapping stage. [Combined test procedure](CONTROLLED_DLL_INITIALIZATION.md#combined-crt-and-process-services-0428)

### Shared startup services (0.4.27)

The shared process resolves read-only Win32 file opens, synchronous reads, file sizes, 64-bit seeks and file-handle closes. It serves up to eight owned handles for regular files directly under the selected SSD folder. It stages up to 64 KiB per guest read in 4 KiB host requests and checks the backing file identity before and after each request. The iOS host reuses the SSD bridge's directory, identity and positional I/O operations. The independent storage probe checks the executable header through these same adapters and records its result separately from guest calls made during DLL initialization. Windows access modes beyond the bounded read-only subset, subdirectories, asynchronous I/O, CRT stream objects and non-file handles remain outside this provider. [Win32 file creation](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfile2) · [Win32 seeking](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfilepointer)

The CPU XMem provider implements the default allocation and release entry points and the retail tools-memory query. It adapts the pinned upstream attribute layout and accounts for alignment in the existing guest heap budget. The main executable exports a table of allocation hooks. Each hook leads to a lifted function that can dispatch through a guest pointer. Those functions require checked executable coverage and verified dynamic dispatch before the hook-dependent calls can run. GPU allocations, physical pages and 32-bit address reservations require their own checked memory providers. The reviewed upstream D3D12 initialization depends on those providers as well as native queue, descriptor and resource lifetimes. [Pinned BareMetalVI-iOS XMem](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-hle/src/modules/xmem.rs)

| Reachable module | Windows live IAT | Lifecycle or first static gap |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 38/60 | XMemFree |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 75/187 | _callnewh |
| XboxBvhBuilder | 42/57 | D3D12SerializeVersionedRootSignature |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 87/198 | _fseeki64 |
| Main executable | 281/587 | SetProcessPriorityBoost |

The private import report records every ordinary IAT slot, its provider and resolution. Windows bound 620/1,186 slots. The 566 unresolved slots represent 461 distinct provider-and-symbol pairs across the reachable images. Three static TLS blocks were installed, and no real TLS callbacks ran. The main executable entry still requires the complete checked lift, remaining providers and successful dependency initialization. [Combined storage preflight](CONTROLLED_DLL_INITIALIZATION.md#combined-startup-services-preflight-0427)

The two Windows sessions passed the independent SSD path probe and the three eligible DLL lifecycles. The measured sessions took 45.0 ms and 40.6 ms, with a peak working set of approximately 320 MiB. Both finished with zero live allocations or runtime slots. The three DLL lifecycles made no file calls. The Windows regression suite passed all 66 tests.

### Shared guarded process preflight (0.4.26)

The private process preflight registers the main executable alongside seven reachable DLLs in the checked RT_MULTI registry. It maps the original PE headers and section bytes from the verified SSD input into a temporary guest image. The executable's original bytes stay outside the framework. The loader applies DIR64 relocations, checks the original IAT values before writing bindings and verifies the resulting cross-module targets. The session owns the initial stack, TEB, a minimal PEB with the executable image base, command line, and three static TLS blocks. The process adapters expose named Win32 behavior for this isolated guest, with no inherited handles or environment.

| Reachable module | Windows live IAT | Shared lifecycle |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Attach and detach returned 1 |
| Bink2Scarlett | 32/60 | Gated at XMem provider coverage |
| VCRuntime140_1 | 34/34 | Attach and detach returned 1 |
| MSVCP140 | 72/187 | Gated at CRT and Win32 provider coverage |
| XboxBvhBuilder | 42/57 | TLS block installed. Attach gated at D3D12.X and XMem coverage |
| FidelityFX loader | 22/22 | Attach and detach returned 1 |
| libHttpClient.GDK | 81/198 | TLS block installed. Attach gated at CRT file and other provider coverage |
| Main executable | 271/587 | TLS block installed. Callbacks and entry gated |

Two Windows runs registered 8/8 images with 595/1,186 bound imports and zero invalid bindings. The main executable contributed 598,282 DIR64 relocations and 209 cross-module bindings. The three eligible DLLs each returned 1 and detached in reverse order. Their attach and detach paths used 30 import calls in each run. Both runs ended with zero live allocations or runtime slots. They mapped 187,953,152 guest image bytes in total and completed in approximately 41–42 ms. The Windows subprocess peaked around 320 MiB working set with the original executable mapped. This measures the preflight on Windows, including input and guest backing.

The Windows toolchain linked the unsigned 21,537,216-byte iPhoneOS ARM64 framework. It contains three checked executable roots, covering the PE entry and the two TLS callbacks. Four direct targets leave the selected slice, and the complete 440,610-function lift still needs a checked executable registry, including unwind and continuation metadata. The first blocked DLL in the dependency order is Bink2Scarlett, with an unresolved XMem slot. The main executable has 316 unresolved imports. The process gate also requires complete checked code and successful dependency initialization. No real executable root ran.

The process layout follows `crates/baremetal-loader/src/native/teb.rs` and uses the pinned `native/run.rs` lifecycle pattern and `crates/baremetal-recomp/src/rt_host.c` dispatch. The bounded command-line, startup-info, process-ID and time behavior adapts `crates/baremetal-hle/src/host_posix/system.rs`. The private `startup-import-coverage.json` groups the remaining 591 slots by service and exact provider/symbol. Graphics still needs checked guest objects and allocations at the upstream D3D12.X dispatch boundary. Storage still needs a Windows file and handle adapter over MetalCity's existing SSD reads. [Pinned BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [Win32 startup information](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getstartupinfow)

The signed iPhone result is pending. Use the [combined process preflight](CONTROLLED_DLL_INITIALIZATION.md#combined-process-preflight-0426) when the 0.4.26 generic app is available.

### Shared guarded DLL startup (0.4.25)

The shared session builds the seven reachable DLLs against a single pinned RT_MULTI host, checked memory registry, import table and execution supervisor. The module planner reuses the cached lift sources after hash validation and checks code targets against lifted dispatch entries. It resolves named and ordinal exports and the existing resolver's bounded forwarder chains. Live registration and rebasing precede IAT writes and verification. Dynamic lookup and dispatch are limited to images whose attach is in progress or complete.

| Reachable module | Windows live IAT | Shared attach result |
| --- | ---: | --- |
| VCRuntime140 | 41/41 | Returned 1 |
| Bink2Scarlett | 32/60 | Gated. First unresolved slot is XMemFree |
| VCRuntime140_1 | 34/34 | Returned 1 |
| MSVCP140 | 71/187 | Gated by CRT and Win32 service gaps |
| XboxBvhBuilder | 42/57 | Gated by D3D12.X and XMem imports |
| FidelityFX loader | 22/22 | Returned 1 |
| libHttpClient.GDK | 81/198 | Gated by CRT file and other service gaps |
| Main executable | 0/587 | Entry unattempted. 321 slots lack a bounded provider or local export candidate |

Two Windows runs registered all seven DLLs and bound 323 of 599 ordinary imports. The three eligible modules detached in reverse order with return value 1 and zero live allocations or runtime slots. The session mapped 2,957,312 bytes of PE images, assigned the static TLS indices for XboxBvhBuilder and libHttpClient.GDK, and initialized both blocks on the supervised thread. These two plans have no TLS callbacks. Actual guest thread creation and the main executable's TLS callbacks remain pending. The measured Windows sessions took about 2–4 ms with approximately 27 MiB peak subprocess working set.

The private inventory groups remaining imports by provider, symbol and subsystem. The first blocked module in dependency order is Bink2Scarlett. The XMem allocator requires allocation attributes, title allocator hooks and a separate graphics-memory policy. Its file imports also require checked guest handles over the SSD service. The main executable still needs a linked checked image, process parameters and thread setup. Its D3D12.X device calls, descriptor and queue lifetimes, and GPU memory mapping remain unsupported in this session. The existing on-device shader compiler and persistent cache remain the graphics integration points.

The new bounded adapters follow the pinned UCRT heap, string and errno implementations. Guest realloc preserves the original allocation on failure. C-locale classification and conversion match the Windows reference on ASCII input. String scans and UTF-16 comparisons use checked guest ranges and a scan limit. The performance frequency matches the existing nanosecond counter. Full locale selection, stdio handles, system and Xbox services are separate integration groups.

The combined iPhone diagnostic verifies the SSD identities, runs the paired reference, and executes the same shared DLL session when the boundary checks pass. The 0.4.25 iPhone result is pending. [Private packaging and test](CONTROLLED_DLL_INITIALIZATION.md#combined-shared-startup-diagnostic-0425)

### 0.4.24 Windows startup audit

The local auditor rechecked the original PE hashes and all 18 cached ARM64 libraries. The ordinary import graph reaches eight modules with 1,186 slots, 792 unique import pairs and no cycles. The graph tracks strongly connected groups and local forwarder chains. Delay imports are inspected separately, and runtime loading has yet to be observed.

| Module in dependency order | Ordinary slots | Slots without a bounded provider or local export candidate | Lifecycle evidence |
| --- | ---: | ---: | --- |
| VCRuntime140 | 41 | 0 | iPhone attach and detach verified with FidelityFX. Windows also verified the CRT pair |
| Bink2Scarlett | 60 | 29 | Blocked by XMem and file providers |
| VCRuntime140_1 | 34 | 0 | Windows attach and detach verified with VCRuntime140 |
| MSVCP140 | 187 | 130 | Blocked by CRT and API-set providers such as realloc |
| XboxBvhBuilder | 57 | 16 | Static TLS template validated. Graphics and XMem providers pending |
| FidelityFX loader | 22 | 0 | iPhone and Windows attach and detach verified with VCRuntime140 |
| libHttpClient.GDK | 198 | 122 | Static TLS template validated. CRT file and other providers pending |
| Main executable | 587 | 339 | Static TLS template and two callback addresses validated. Entry unattempted |

The other ten cached modules are outside ordinary startup reachability. Their runtime loading and initialization remain unverified. The private audit retains each import row, including its module and ordinal or name, forwarder resolution and the candidate classification. Across the reachable graph there are 235 bounded-provider candidates, 315 local export candidates, 456 unverified API-set slots, 174 unresolved slots, and 6 upstream-symbol candidates. The whole-graph live binding count is zero. The observed 75/75 and 63/63 bindings belong to separate paired sessions.

The reuse audit adapted the per-thread TLS layout from `baremetal-loader/src/native/teb.rs` and the dependency-first lifecycle and reverse rollback from `native/run.rs`. MetalCity keeps the TLS vector and blocks in its checked region registry. Two synthetic contexts exercised process and thread notifications, isolation, and rollback on Windows. The real TLS index locations and callback targets are recorded in the private audit. Live title TLS index writes, main-process state, thread creation and real TLS callback dispatch are still pending. The main PE requests a 1 MiB stack reserve and 4 KiB initial commit.

The checked lift audit transformed 289/289 units for the eight reachable modules, including all 280 executable units. Windows cross-compiled nine guarded objects for the seven DLLs and checked their memory and budget symbols. Those objects are private build evidence. Full-title libraries in the inspection IPA come from the cached batch and require a shared checked runtime before execution. The paired diagnostics continue to use their own checked ARM64 framework.

Static main imports identify `D3D12ConfigureVirtualMemoryX`, `D3D12SerializeVersionedRootSignature`, and `D3D12XboxCreateDevice` from `d3d12_xs.dll`. The upstream `modules/d3d12x.rs` device entry delegates to the GPU backend and registers the XMem allocator and page mapper. The graphics core PE is outside the static main dependency closure. Live graphics setup needs a checked resource allocator, descriptor and queue lifetimes, and a bridge to MetalCity's existing shader converter and cache. Keep these imports unresolved until those services are connected.

The executable also imports `CreateFileW`, `ReadFile`, and `SetFilePointerEx`. SSD identity reads stay bounded and security scoped. Live startup file calls need a Win64 path and handle adapter over the existing SSD service. Dynamic loading requires the module lifecycle from upstream `launch.rs::load_late` to be tied to the checked registry and thread state.

### Combined 0.4.24 diagnostic

Use the [private packaging and iPhone instructions](CONTROLLED_DLL_INITIALIZATION.md#combined-startup-diagnostic-0424). The combined log reports the SSD identities, dependency and import candidates, guarded objects, static TLS plans, and the live CRT pair as separate stages. Full-title registration and executable entry stay gated.

The iPhone 17 verified 63/63 pair bindings on 0.4.22. Windows verified the 0.4.23 pair's guarded attach and detach. The 18 cached title modules still require their own checked execution path. Full-title preflight groups imports for dynamic library resolution, thread and work creation, and graphics API entry points across the 18 prepared modules. The retained batch data supplies individual unresolved imports. Live title-wide binding, guest memory guards, TLS, and execution of the title-specific handlers and entry points still gate startup.

The refreshed Windows archive matched all 18 original PE identities. Its reachable graph contains eight modules and 1,186 ordinary IAT slots. The static inventory identifies 235 bounded provider candidates, 315 local export candidates, 6 upstream symbol candidates requiring integration, 456 unverified API-set slots and 174 other unresolved slots. Across all 18 modules, it identifies 28 dynamic library resolution slots, 9 thread or work creation slots and 5 graphics API entry slots. The full-title preflight has performed no live IAT writes. Windows verified packaging with the existing 0.4.21 app shell. The combined controlled attach report requires the 0.4.23 app.

For graphics, the fork's `baremetal-hle/src/modules/d3d12x.rs` is the HLE boundary. `baremetal-metal/src/residency.rs` provides a reference for Metal residency and command retirement. Integrate GPU addresses, descriptors and resource lifetime behind that boundary while preserving MetalCity's device shader converter and internal cache. The fork's `modules/gpk/packed.rs` reads its pack format. MetalCity's existing security-scoped SSD streaming path should supply file reads through a storage adapter before integrating an asset backend with that runtime.
