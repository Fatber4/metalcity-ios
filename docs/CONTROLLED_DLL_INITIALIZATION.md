# Controlled DLL initialization diagnostic

For the full-title milestone, the same paired and boundary frameworks can be included alongside the [full-title preparation preflight](FULL_TITLE_AOT.md) in one private IPA.

## Status

**DEVICE VERIFIED** — The iPhone 17 log for build 0.4.16 (93) reports 8/8 synthetic ARM64 cases, 256 checks in each loop, clean teardown and 5.96 GB sampled headroom. It reconfirms 54/63 bindings, with 21/22 for the FidelityFX loader, 33/41 for VCRuntime and 2/2 cross-module bindings. Both real initializers were blocked.

**DEVICE VERIFIED** — Build 0.4.18 (95) repeated the 8/8 synthetic pass and 54/63 real bindings. Cleanup passed, both initializers stayed blocked, and the paired diagnostic reported about 5.95 GiB process headroom.

**DEVICE VERIFIED** — On iPhone 17, 0.4.20 (97) passed all 9/9 synthetic boundary cases, including recovery after a cross-image trap. The paired run bound 54/63 imports and both cross-module targets, released all resources and reported 5.95 GiB process headroom. Both real initializers were blocked.

**DEVICE VERIFIED** — On iPhone 17, 0.4.21 (98) bound 22/22 FidelityFX and 38/41 VCRuntime slots. All 9/9 execution boundary cases and the runtime adapter checks passed, with 5.95 GiB process headroom and no live allocations or handles. Neither real initializer ran.

**LOCALLY VALIDATED** — The 0.4.22 Windows runtime verified 22/22 FidelityFX and 41/41 VCRuntime slots and 2/2 cross-module bindings. The native Windows exception reference passed 5/5, and the lifted Windows runtime passed 11/11 synthetic exception cases on two consecutive runs. The ARM64 device framework linked. Both real initializers remain gated, with VCRuntime first in the attach plan.

**DEVICE VERIFIED** — The 0.4.22 (99) iPhone 17 log confirms 9/9 boundary cases, 11/11 lifted exception cases, all 63 bindings, both cross-module targets and clean teardown. Sampled process headroom was 5.95 GiB. Real entry points were skipped in that build.

**LOCALLY VALIDATED** — The 0.4.23 Windows lifted runtime passed 9/9 checked memory and rollback cases twice. VCRuntime and FidelityFX each returned 1 on attach in two consecutive executions. The pair detached in reverse order with zero live allocations or runtime slots. VCRuntime attach used seven imports, 93 checkpoints and 77 memory checks. FidelityFX used ten imports, 216 checkpoints and 167 memory checks. The Windows toolchain also linked and inspected the unsigned iPhoneOS ARM64 framework.

**DEVICE VERIFIED** — On iPhone 17, 0.4.23 (100) bound all 63 slots and both cross-module targets. VCRuntime and FidelityFX each returned 1 on attach and detach. Cleanup reported zero live resources, 49.4 MB footprint and 5.95 GiB process headroom. The measured attach calls took 5.5 and 11.46 microseconds.

**LOCALLY VALIDATED** — On 0.4.24, Windows bound 75/75 imports in the VCRuntime and VCRuntime140_1 pair, including all four cross-module targets. Both DLLs returned 1 on attach and detach in two runs. Cleanup reported zero live allocations and slots. The original VCRuntime and FidelityFX pair also passed the updated Windows diagnostic.

The private PE reports show two lifted entries and no static TLS directories or delay imports. The dependency precedes the primary image. Verification found 209 relocations, 364 function mappings and both cross-module targets. The primary has ten chained unwind records. The dependency has two version-2 unwind records. All five language-handler addresses are present in the lifted registry. The original two DLLs, versions and detailed reports stay in the local workspace. Microsoft's public FidelityFX sample loads the graphics API exports explicitly after loading its DLL. Its public SDK documentation does not establish the entry-point requirements of this exact binary. [Microsoft FidelityFX sample](https://github.com/microsoft/Xbox-GDK-Samples/blob/main/Samples/Graphics/AMD_FSR/readme.md) · [AMD Xbox documentation](https://gpuopen.com/xbox/)

## Synthetic execution boundary

The Windows tool builds a project-owned x86-64 PE and lifts both fixture functions using BareMetalVI-iOS at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. Clang inserts basic-block checks into the generated guest units. The host translation unit has no instrumentation. A thread-local C supervisor owns the checkpoint budget and recovers from explicit stops using a C jump scope. The native iOS fixture uses upstream `crates/baremetal-recomp/src/rt_host.c` for RT_MULTI dispatch, raw imports, nested guest calls and thread context. After a stop it clears guest call-frame state before reusing the thread. This does not attempt to interrupt host I/O, recover from native signals or provide a general guest sandbox. The verified compiler pin and GPL attribution stay in place. [Clang instrumentation](https://clang.llvm.org/docs/SanitizerCoverage.html) · [Pinned BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3)

Windows runs the lifted C with a small host driver and passed nine cases twice at both `-O0` and `-Oz`. The cases cover direct return, loop exhaustion, invalid indirect dispatch, guest termination, CRT abort, default C++ termination, a nested import with a lifted loop, a cross-image illegal instruction and a direct call after recovery. The nested import also validates fifth and sixth Win64 stack arguments and reads an integer, double and guest pointer from a bounded eight-byte-slot argument list. Windows cross-linking separately checks the actual ARM64 objects for their budget-hook relocations. The signed iPhone run exercises the pinned RT_MULTI host in the app process.

### Checked runtime adapters

| Group | Prepared behavior and limits |
| --- | --- |
| Guest termination | Reuses the synthetic supervisor for the current-process pseudo handle, CRT abort and the default C++ terminate policy. A foreign handle returns error 6. The guest cannot register a signal or terminate handler in this session. |
| Secure CRT formatting | The pinned format engine receives Win64 arguments through the owned stack and checked memory reader. It commits a bounded result to the guest destination and sets guest EINVAL or ERANGE on supported error paths. Only default C locale and option bits zero are supported. The session returns the error without invoking guest invalid-parameter callbacks. |
| DLL exception filter | Uses the pinned default continue-search disposition. Native Windows UCRT returned the same disposition for C++ exceptions, access violations, illegal instructions, integer divide-by-zero, breakpoints and floating-point divide-by-zero. |
| AMD64 frame unwinding | The pinned one-frame walker receives immutable registered PE metadata and a bounded guest stack. The adapter verifies the caller PC and output ranges before committing the Win64 context. Local tests exercise chained and version-2 records and malformed inputs. The optional nonvolatile context-pointer array must be null. |
| Exception dispatch | `RaiseException` captures the Win64 return context and dispatches to checked guest language handlers. The supported dispositions are search and continuation at the original return PC and stack pointer. Both unwind APIs run termination handlers and restore a live lifted frame at an emitted landing pad. |
| Exception limits | Collided unwinds, C++ unwind consolidation, changed PC or stack pointer during ordinary continuation, and native fault delivery are outside the verified path. Unknown destinations, invalid dispositions, exhausted budgets and unhandled exceptions stop the guest session through the supervisor. |
| DLL initialization | The opt-in diagnostic requires the independent execution boundary to pass, sufficient process headroom, both lifted entries, complete bindings and a dependency-first plan without static TLS or delay imports. It calls both entries with Win64 attach arguments and a null third argument, then detaches in reverse order. |

The ARM64 adapter build reuses the pinned `host_posix/ucrt/{format,convert}.rs` and `native/seh/{context,unwind}.rs`. Exception dispatch adapts the pinned two-pass frame traversal, call context and `rt_resume` interface to MetalCity's registry and stop boundary. Preparation checks that each allowed target appears in the owning lifted function's resume switch. Windows uses the pinned RT_MULTI dispatch with test-only platform calls for the lifted comparison. The compiler revision and GPL attribution stay in place. [Windows software exception contract](https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-raiseexception) · [Windows unwind contract](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlunwindex)

### Lifted guest memory and rollback

The paired build checks the pinned lifter's scalar, floating-point, vector, string-copy and supported locked atomic operations before they touch guest memory. Ordered helpers and atomic builtins retain their original ordering. The guard checks the entire access against one registered region and rejects writes to executable or read-only memory. It uses PE section and header permissions, the current guest stack, owned heap blocks, the bounded TEB and the existing CRT and exception regions. Regions from either registered DLL can be addressed. Unsupported wait instructions, invalid dispatch targets and unaligned locked atomics stop the diagnostic.

The source adapter rejects unfamiliar raw copy and atomic forms and disables the upstream debug memory probe in the guarded units. The reviewed scope covers this pair and its generated units. The cached full-title units, native fault delivery, Windows TLS setup, and general concurrent guest execution remain outside the checked path. Checkpoints and a host stack margin give cooperative stops.

The implementation reuses `baremetal-recomp/src/rt.h` for the actual memory operations and `lift/bits.rs` for string and atomic instruction lowering. It extends the RT_MULTI host in `rt_host.c`. The loader's `native/run.rs` provides the attach and detach ordering, and the UCRT handlers inform the paired runtime's cleanup. The upstream launch code and `tools/lift-win` full-title pipeline have broader lifetimes and remain separate from this bounded, single-threaded diagnostic.

Each failed session discards its image backing and clears host-owned heap, FLS, critical sections, module references, and CRT callback state. Guest callbacks run during ordinary guest cleanup. A supervisor stop discards pending callbacks and releases their host-owned resources. The synthetic fixture exercises null and overflowing reads, a vector write beyond an allocation, a write to a read-only peer image, an unaligned atomic, guest termination, budget exhaustion and an unhandled exception. Each stop follows a partial setup with a heap allocation, an FLS slot, a held critical section and a registered callback. A final guest call succeeds and executes its callback through the CRT exit routine.

The report includes a microbenchmark of 8,192 fixed byte reads from a registered PE header. Windows measured approximately 8–9 ns extra per checked read in the two reported runs. This measures a warm region lookup.

## Build and package privately

Manually run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with default inputs after publication. Download `MetalCity-generic-unsigned.ipa` and `metalcity-build-metadata.json` from **windows-ios-toolchain** and confirm the 0.4.23 commit in the metadata. Use the same run's **title-boundary-windows-evidence** artifact for the two-image fixture or reuse the local fixture below.

Run these commands from the repository root with the usual Visual Studio developer environment. The pair directory contains the local inspection build and the boundary directory contains the synthetic build. The final output must be a fresh path under `build/title-inspection`.

~~~powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:METALCITY_AOT_UPSTREAM = (Resolve-Path .\.external\research\BareMetalVI-iOS).Path
$env:CARGO_TARGET_DIR = (Resolve-Path .\build\loader-abi-v3\cargo).Path
rustup target add aarch64-apple-ios --toolchain 1.98.1
$generic = '.\build\generic-full-title-0.4.23\MetalCity-generic-unsigned.ipa'
$pair = '.\build\title-inspection\checked-attach-0.4.23-final'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-controlled-initialization-0.4.23-unsigned.ipa'
$ipa = '.\build\title-full\MetalCity-full-title-preflight-0.4.23-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $pair $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Paired packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

To rebuild the paired framework, run `python .\tools\windows\title_inspection.py prepare $primaryPE $primaryPrior $freshOutput --dependency $dependencyPE $dependencyPrior` using the original DLLs and their matching cached AOT report directories. For a fresh synthetic boundary framework, run `python .\tools\windows\title_boundary.py build $freshBoundaryOutput`. Both output paths must be unused. The paired framework and combined IPA stay local.

## iPhone test

1. For a standalone SideStore test, sign and install the combined IPA and open MetalCity from the Home Screen. For a LiveContainer test, import it into the intended signed LiveContainer host and open it from there. Record which method you used. Memory samples describe the running process. See the [signing and memory guide](IOS_MEMORY_SIGNING.md).
2. With the SSD connected, run **Diagnostics → CPU and System APIs → Check preparation against SSD executables** and select the title folder. Expect 18 matched PE identities, plus the module dependency and startup reports.
3. Run **Run controlled DLL initialization diagnostic** twice without restarting. Expect **9/9** for the execution boundary, **11/11** for exception dispatch, **9/9** for checked memory and rollback, **63/63** imports and **2/2** cross-module targets. Check each real attach and detach line. In the Windows reference, both attaches returned 1 and cleanup reported zero live resources. On iPhone, retain any stop reason, checkpoint count and generated-source location.
4. Return the SSD preflight log, both initialization logs, app build, device model and iOS version, signing and launch method, and the workflow link. Keep the local proprietary frameworks, IPA and detailed private reports off GitHub.

## Combined startup diagnostic (0.4.24)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with default inputs. Download **windows-ios-toolchain** and extract the generic IPA and build metadata to `build/generic-full-title-0.4.24`.

The Windows audit and CRT pair are already prepared in the local build directories below. The audit can be reproduced from the original SSD folder and the cached build with `python .\tools\windows\title_startup_audit.py $title .\build\title-full\local $freshAudit --compile-dlls`. The optional compile step builds guarded objects for the reachable DLLs. The main executable receives a source audit.

~~~powershell
$generic = '.\build\generic-full-title-0.4.24\MetalCity-generic-unsigned.ipa'
$pair = '.\build\title-inspection\startup-crt-family-0.4.24'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-pair-0.4.24-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-0.4.24-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $pair $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Paired packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

Sign and install the final IPA, connect the SSD, and run **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. Select the title folder. A passing run reports **18/18** SSD PE identities, **9/9** ARM64 boundary cases, **11/11** exception cases, **9/9** checked-memory and rollback cases, synthetic TLS PASS, **75/75** paired imports, and **4/4** cross-module targets. Check that both CRT DLLs return 1 for attach and detach and cleanup reaches zero. The full-title log reports zero live registrations and a gated main entry.

Send the complete combined log, workflow link, device and iOS version, and signing and launch method. Keep the package and private audit on the local machine.

## Combined shared startup diagnostic (0.4.25)

After publication, run **BareMetalVI AOT Subsystem CI** with default inputs on `feature/controlled-initialization`. Extract **windows-ios-toolchain** to `build/generic-full-title-0.4.25` and check its build metadata.

The shared runtime framework uses the verified VCRuntime and FidelityFX pair as a reference and adds all seven reachable DLLs to one checked session. The Windows builder accepts `--startup-batch $title .\build\title-full\local` on the paired `title_inspection.py prepare` command. It validates cached lift receipts and records a repeatable Windows shared-startup report. Only local outputs contain title data.

~~~powershell
$generic = '.\build\generic-full-title-0.4.25\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\shared-startup-0.4.25-arm64'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-shared-startup-0.4.25-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-0.4.25-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Shared framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

Sign and install the final IPA, connect the SSD and select it through **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. The Windows reference predicts 18/18 PE matches, the successful paired reference, 7/7 shared DLL registrations, 323 bound slots, two TLS blocks, and three successful attaches and detaches. Expect zero live allocations or slots and a gated main entry. Send the complete combined log, build number, iOS version, signing method, and workflow link.

## Combined process preflight (0.4.26)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs. Download **windows-ios-toolchain** and extract it to `build/generic-full-title-0.4.26`. Check that `metalcity-build-metadata.json` identifies the new commit and that the generic IPA is from the same run.

From the repository root, use the linked Windows process-preflight framework and the previously validated synthetic boundary. To rebuild the process framework, add `--include-executable` after `--startup-batch $title .\build\title-full\local` on the paired preparation command and use a fresh output directory. Its `manifest.json` must include `"startupProcessVersion": 1`.

~~~powershell
$generic = '.\build\generic-full-title-0.4.26\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\executable-preflight-0.4.26-arm64'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-process-preflight-0.4.26-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-process-0.4.26-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Process framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

1. Sign and install `MetalCity-combined-process-0.4.26-unsigned.ipa`. Connect the SSD and open **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. Select the title folder.
2. Compare the log with the Windows reference. Expect 18/18 original PE identity matches, the 9/9 execution boundary and 63/63 paired check, then the separate shared process report. The shared report should show 8/8 registered images, 598,282 executable DIR64 relocations, 595/1,186 bound imports and three TLS blocks. Three DLLs should attach and detach. The main entry and both executable TLS callbacks should remain gated, and cleanup should reach zero.
3. Run the same combined diagnostic a second time without restarting the app to check reuse after teardown. Return both complete log sections, including sampled memory, the workflow link, app version and build, iOS version and signing method. Keep the IPA and private import inventory local.

## Combined startup services preflight (0.4.27)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs. Extract **windows-ios-toolchain** into `build/generic-full-title-0.4.27`. Confirm that `metalcity-build-metadata.json` identifies the same commit as the workflow. The process framework's `startupProcessVersion` is 2. The packager checks that the generic app supports this version.

From the repository root, package the verified Windows outputs with the generic IPA.

~~~powershell
$generic = '.\build\generic-full-title-0.4.27\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.27-verified'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.27-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.27-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup services framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

1. Sign and install the combined IPA, connect the SSD, and run **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. Select the title folder.
2. Check 18/18 PE identities, the synthetic execution boundary, the paired lifecycle and the shared SSD path probe. The Windows reference shows 8/8 registered images, 598,282 executable DIR64 relocations, 620/1,186 live bindings, three TLS blocks and three successful DLL attaches and detaches. Guest file calls during those DLL lifecycles were zero. Executable callbacks and entry should stay gated. Check that the session reports zero live resources after cleanup.
3. Repeat the combined diagnostic in the same app session. Return both full logs with memory measurements, the workflow link, exact app build, iOS version and signing method.

## Combined CRT and process services (0.4.28)

Run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` after publication. The workflow takes no inputs. Download **windows-ios-toolchain** from the run, extract it to `build/generic-full-title-0.4.28` and confirm that `metalcity-build-metadata.json` reports version 0.4.28 and the selected commit. Use the private framework and cached batch already prepared on Windows.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.28\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.28-release'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.28-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.28-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA. Connect the SSD and select the title folder from **Diagnostics → CPU and System APIs → Run combined startup diagnostic**.
2. Check 18/18 SSD PE identities, the synthetic boundary and the paired lifecycle. The shared process should report 8/8 registrations, 598,282 executable relocations, 659 live bindings, three static TLS blocks and three successful DLL attaches and detaches. Check `Shared SSD Win32 and CRT binary stream probe PASS` and the separate guest file counters. The real TLS callbacks and executable entry remain gated. Cleanup should report zero live allocations and slots.
3. Repeat the combined diagnostic without restarting. Return both complete logs, including the SSD identity footprint line and memory samples, plus the workflow link, app version and build, iOS version and signing method. Keep the IPA and private reports local.

## Combined scratch and allocator diagnostic (0.4.29)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization`. It takes no inputs. Download **windows-ios-toolchain** and extract it to `build/generic-full-title-0.4.29`. Use the 0.4.29 generic IPA from that run. The new private framework uses startup process ABI v3, and the packager checks that the generic app exposes the matching diagnostic.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.29\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.29-release'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.29-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.29-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA, connect the SSD, and select the title folder from **Diagnostics → CPU and System APIs → Run combined startup diagnostic**.
2. Check both `Private CRT scratch probe PASS` and `Shared SSD Win32 and CRT binary stream probe PASS`. Expect 18/18 SSD PE identities, eight registered images, 598,282 executable relocations, 688 bindings, three DLL attaches and detaches, and zero live allocations or slots. Both XMem wrappers and their immediate callees should be present in the checked slice. The main entry and real TLS callbacks remain gated.
3. Repeat within the same app session. Return both complete logs including memory data, the workflow link, app version and build, iOS version, and signing method. Keep the IPA and private reports local.

## Combined runtime services diagnostic (0.4.30)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with no inputs. Download **windows-ios-toolchain**, extract it to `build/generic-full-title-0.4.30`, and confirm the artifact metadata identifies the 0.4.30 commit. The generic app must expose both startup process ABI v3 and the new runtime probe. The packager checks both app markers.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.30\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.30-final'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.30-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.30-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA. Connect the SSD and select the title folder from **Diagnostics → CPU and System APIs → Run combined startup diagnostic**.
2. Check 18/18 SSD PE identities and both storage probes. Check the formatting, root-signature blob, XMem region query and rebased allocator-table results. The shared process should report 8/8 registered images, 598,282 executable relocations, 705 bindings, 10 checked executable functions, three successful DLL attaches and detaches, and clean teardown. The main entry and real TLS callbacks stay gated.
3. Run the same diagnostic again in the same app session. Return both complete logs, including the SSD identity footprint line and memory samples, plus the workflow link, app version and build, iOS version and signing method. Keep the IPA and private reports local.

## Combined synchronization and CRT diagnostic (0.4.31)

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs. Download **windows-ios-toolchain** and extract it to `build/generic-full-title-0.4.31`. Check that `metalcity-build-metadata.json` records version `0.4.31` and the commit you ran. Use the unsigned generic IPA. The private packaging steps reuse the local ARM64 runtime, the verified synthetic boundary and the saved 18-module AOT output.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.31\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.31-final'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.31-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.31-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA. Connect the SSD, tap **Diagnostics → CPU and System APIs → Run combined startup diagnostic**, then select the original title folder.
2. Check 18/18 SSD PE identities and the shared startup line. The expected result is 8/8 registered images, 775 live bindings, three static TLS blocks, and three DLLs attached and detached. Check the SSD, scratch, formatting, root-signature and XMem probes, then look for zero live allocations or slots. XboxBvhBuilder should report 57/57 bindings and a dependency gate. The main entry should report `attempted false`. Real TLS callback execution remains pending.
3. Repeat within the same app session. Send the two combined logs with the workflow link, app version and build, device model, iOS version and signing method. Keep the title-specific IPA and the full private reports local.

## Combined supervised worker and CRT diagnostic (0.4.32)

Once the commit is published, run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs. Download **windows-ios-toolchain** into `build/generic-full-title-0.4.32`. Check the tested commit, `0.4.32` release version and build number in `metalcity-build-metadata.json`. The packager requires the worker-aware generic app and checks the framework's provenance.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.32\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.32-final'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.32-unsigned.ipa'
$batch = '.\build\title-full\local'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.32-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired $batch $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA, connect the SSD, and select the original title folder from **Diagnostics → CPU and System APIs → Run combined startup diagnostic**.
2. Look for `Supervised synthetic workers PASS` in the paired section. The expected shared-process result is 18/18 SSD PE identities, eight registered images, 790 bindings, three static TLS blocks, three successful DLL attaches and detaches, and zero live allocations or runtime slots. The checked main slice contains 31 functions. Main entry and commercial TLS callbacks remain gated.
3. Repeat within the same app session. Send both combined logs, including memory samples, the workflow link, app version and build, iOS version, device model and signing method. Keep the IPA and private reports local.

## Combined startup diagnostic (0.4.34)

After the commit is published, manually run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs. Download **windows-ios-toolchain** and extract it under `build/generic-full-title-0.4.34`. Check that `metalcity-build-metadata.json` identifies version 0.4.34 and the same commit as the workflow run.

Use the prepared Windows framework and the existing cached batch and execution-boundary outputs. Run the following in PowerShell.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.34\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.34-locale'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.34-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.34-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the combined IPA, connect the SSD, and open **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. Select the original title folder.
2. Check for 18/18 SSD PE identities and the supervised synthetic worker pass. That probe also covers both CRT quick-exit cases. Compare the shared process report with the Windows reference of 823/1,186 bindings, three DLLs attached and detached, three static TLS blocks, and zero remaining allocations or runtime slots. Bink and executable startup remain gated in the iPhone diagnostic.
3. Repeat the same diagnostic in the same app session. Send both full logs with the workflow link, device model, iOS version, app build, signing and launch method, and the reported memory lines. Keep the IPA and private reports local.

### Private Windows DLL traces

In the Windows AOT environment, append `--trace-dll msvcp140.dll --trace-dll XboxBvhBuilder.dll --trace-dll Bink2Scarlett.dll --trace-dll libHttpClient.GDK.dll` to the `title_inspection.py prepare` command for a new output directory. This option requires `--startup-batch` and `--include-executable`. Valid names are reachable DLLs from the prepared batch.

The strict output goes to `windows-shared-startup.log`. Each opt-in run writes `windows-dll-trace-N.log` in target order. Check the `modules` records for actual attach and detach returns and callbacks. `unresolvedAccess` identifies an import if a checked IAT access stopped execution. The top-level `status` describes the diagnostic session and cleanup. The individual module records describe initializer success or failure. Keep the trace logs local.

## Combined worker teardown diagnostic (0.4.33)

Run **BareMetalVI AOT Subsystem CI** on `feature/controlled-initialization` with its default inputs after publishing the commit. Download **windows-ios-toolchain** into `build/generic-full-title-0.4.33`. Confirm that `metalcity-build-metadata.json` identifies the tested commit and version 0.4.33.

The private framework is prepared under `build/title-inspection/startup-services-0.4.33-release`. To regenerate it, use the Windows AOT environment and the cached lifts for the exact original FidelityFX loader and VCRuntime DLL. The preparation command takes the SSD folder as its batch root and verifies the executable against the saved private inventory.

~~~powershell
Set-Location 'C:\Users\Fatber\Documents\MetalCity'
$generic = '.\build\generic-full-title-0.4.33\MetalCity-generic-unsigned.ipa'
$shared = '.\build\title-inspection\startup-services-0.4.33-release'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-startup-services-0.4.33-unsigned.ipa'
$audit = '.\build\title-full\startup-audit-0.4.24\startup-audit.json'
$ipa = '.\build\title-full\MetalCity-combined-startup-services-0.4.33-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $shared $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Startup framework packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa --startup-audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
Get-Item $ipa | Select-Object -ExpandProperty FullName
~~~

1. Sign and install the final IPA, connect the SSD, and open **Diagnostics → CPU and System APIs → Run combined startup diagnostic**. Select the original title folder.
2. Check for `Supervised synthetic workers PASS`, `Worker FLS cleanup and image pinning PASS`, and 18/18 SSD PE identities. The shared process should report 800 bindings, the three existing DLL lifecycles, and zero live allocations or runtime slots. XboxBvhBuilder and the executable entry remain gated.
3. Run the same diagnostic again in the same app session. Send both combined logs with the workflow link, device model, iOS version, app build, signing method, and sampled memory. Keep the IPA and private reports local.
