# Controlled DLL initialization diagnostic

For the full-title milestone, the same paired and boundary frameworks can be included alongside the [full-title preparation preflight](FULL_TITLE_AOT.md) in one private IPA.

## Status

**DEVICE VERIFIED** — The iPhone 17 log for build 0.4.16 (93) reports 8/8 synthetic ARM64 cases, 256 checks in each loop, clean teardown and 5.96 GB sampled headroom. It reconfirms 54/63 bindings, with 21/22 for the FidelityFX loader, 33/41 for VCRuntime and 2/2 cross-module bindings. Both real initializers were blocked.

**DEVICE VERIFIED** — Build 0.4.18 (95) repeated the 8/8 synthetic pass and 54/63 real bindings. Cleanup passed, both initializers stayed blocked, and the paired diagnostic reported about 5.95 GiB process headroom.

**DEVICE VERIFIED** — On iPhone 17, 0.4.20 (97) passed all 9/9 synthetic boundary cases, including recovery after a cross-image trap. The paired run bound 54/63 imports and both cross-module targets, released all resources and reported 5.95 GiB process headroom. Both real initializers were blocked.

**DEVICE VERIFIED** — On iPhone 17, 0.4.21 (98) bound 22/22 FidelityFX and 38/41 VCRuntime slots. All 9/9 execution boundary cases and the runtime adapter checks passed, with 5.95 GiB process headroom and no live allocations or handles. Neither real initializer ran.

**LOCALLY VALIDATED** — The 0.4.22 Windows runtime verified 22/22 FidelityFX and 41/41 VCRuntime slots and 2/2 cross-module bindings. The native Windows exception reference passed 5/5, and the lifted Windows runtime passed 11/11 synthetic exception cases on two consecutive runs. The ARM64 device framework linked. Both real initializers remain gated, with VCRuntime first in the attach plan.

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
| DLL initialization | Real execution is gated by unchecked memory accesses in lifted code and unverified CRT rollback. Basic-block checkpoints limit cooperative execution but leave guest loads, stores, atomics and string operations to the existing lifter. The diagnostic verifies registration and IAT values and invokes only its synthetic fixture. |

The ARM64 adapter build reuses the pinned `host_posix/ucrt/{format,convert}.rs` and `native/seh/{context,unwind}.rs`. Exception dispatch adapts the pinned two-pass frame traversal, call context and `rt_resume` interface to MetalCity's registry and stop boundary. Preparation checks that each allowed target appears in the owning lifted function's resume switch. Windows uses the pinned RT_MULTI dispatch with test-only platform calls for the lifted comparison. The compiler revision and GPL attribution stay in place. [Windows software exception contract](https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-raiseexception) · [Windows unwind contract](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlunwindex)

## Build and package privately

For a combined regression run, manually run **BareMetalVI AOT Subsystem CI** on the milestone branch with default inputs after publication. Download `MetalCity-generic-unsigned.ipa` and `metalcity-build-metadata.json` from **windows-ios-toolchain** and confirm the commit in the metadata. Use the same run's **title-boundary-windows-evidence** artifact for the two-image fixture, or reuse the local fixture. Use the generic app from the 0.4.22 milestone.

Run these commands from the repository root with the usual Visual Studio developer environment. The pair directory contains the local inspection build and the boundary directory contains the synthetic build. The final output must be a fresh path under `build/title-inspection`.

~~~powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:METALCITY_AOT_UPSTREAM = (Resolve-Path .\.external\research\BareMetalVI-iOS).Path
$env:CARGO_TARGET_DIR = (Resolve-Path .\build\loader-abi-v3\cargo).Path
rustup target add aarch64-apple-ios --toolchain 1.98.1
$generic = '.\build\generic-full-title-0.4.22\MetalCity-generic-unsigned.ipa'
$pair = '.\build\title-inspection\exception-runtime-0.4.22-final'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$paired = '.\build\title-inspection\MetalCity-controlled-initialization-0.4.22-unsigned.ipa'
$ipa = '.\build\title-full\MetalCity-full-title-preflight-0.4.22-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $pair $boundary $paired
if ($LASTEXITCODE -ne 0) { throw 'Paired packaging failed' }
python .\tools\windows\title_batch.py package $paired .\build\title-full\local $ipa
if ($LASTEXITCODE -ne 0) { throw 'Full-title packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

For a fresh local synthetic framework, run `python .\tools\windows\title_boundary.py build .\build\title-execution\controlled-trap-pair-0.4.20-final` with an unused output directory. Both framework builds and the combined IPA are local artifacts. Preserve the generic input when repackaging.

## iPhone test

1. For a standalone SideStore test, sign and install the combined IPA and open MetalCity from the Home Screen. For a LiveContainer test, import it into the intended signed LiveContainer host and open it from there. Record which method you used. Memory samples describe the running process. See the [signing and memory guide](IOS_MEMORY_SIGNING.md).
2. With the SSD connected, run **Diagnostics → CPU and System APIs → Check preparation against SSD executables** and select the title folder. Expect 18 matched PE identities, plus the module dependency and startup reports.
3. Run **Run controlled DLL initialization diagnostic** twice without restarting. Expect **9/9** for the execution boundary, runtime adapter checks PASS, **11/11** for synthetic lifted exception dispatch, **63/63** import bindings, **2/2** cross-module targets and clean teardown. Both real initializers should report **BLOCKED**.
4. Return the SSD preflight log, both initialization logs, app build, device model and iOS version, signing and launch method, and the workflow link. Keep the local proprietary frameworks, IPA and detailed private reports off GitHub.
