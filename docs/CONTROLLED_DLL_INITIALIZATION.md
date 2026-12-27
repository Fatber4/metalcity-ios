# Controlled DLL initialization diagnostic

For the full-title milestone, the same paired and boundary frameworks can be included alongside the [full-title preparation preflight](FULL_TITLE_AOT.md) in one private IPA.

## Status

**DEVICE VERIFIED** — The iPhone 17 log for build 0.4.16 (93) reports 8/8 synthetic ARM64 cases, 256 checks in each loop, clean teardown and 5.96 GB sampled headroom. It reconfirms 54/63 bindings, with 21/22 for the FidelityFX loader, 33/41 for VCRuntime and 2/2 cross-module bindings. Both real initializers were blocked.

**DEVICE VERIFIED** — Build 0.4.18 (95) repeated the 8/8 synthetic pass and 54/63 real bindings. Cleanup passed, both initializers stayed blocked, and the paired diagnostic reported about 5.95 GiB process headroom.

**LOCALLY VALIDATED** — The 0.4.19 fixture binds the trap test through the IAT to a second lifted image. The pinned runtime's explicit `rt_trap` enters the active C supervisor, which clears callback and frame state before the next case. Windows passed all nine cases twice at each of `-O0` and `-Oz`. The bounded unwind lookup tests also cover a checked return PC in a second registered image. The iPhone execution of this revised fixture is pending.

**LOCALLY VALIDATED** — The 0.4.20 runtime preparation checks registered leaf frames, validates both ends of each synthetic callback stack frame, and introduces a bounded adapter for the pinned printf engine. The refreshed Windows pair retained 21/22 supported primary imports, 33/41 supported dependency imports and dependency-first attach order. Real initialization remains blocked on the same nine import slots and the real execution boundary.

**LOCALLY VALIDATED** — The private Windows preparation reproduced the two lifted entry points, 209 DIR64 relocations, 364 function mappings and nine unresolved slots. The checked frame-walker prototype compares a chained record against Windows, restores a synthetic version-2 context, and rejects truncated metadata, cyclic chains, invalid handler addresses and incomplete stack reads without updating the supplied context. The attach fixture distinguishes a DLL returning false from the supervisor ending guest execution. A stop suppresses further guest callbacks and leaves resource release with the supervisor.

The private PE reports show two lifted entries and no static TLS directories or delay imports. The dependency precedes the primary image. Verification found 209 relocations, 364 function mappings and both cross-module targets. The primary has ten chained unwind records. The dependency has two version-2 unwind records. All five language-handler addresses are present in the lifted registry. The original two DLLs, versions and detailed reports stay in the local workspace. Microsoft's public FidelityFX sample loads the graphics API exports explicitly after loading its DLL. Its public SDK documentation does not establish the entry-point requirements of this exact binary. [Microsoft FidelityFX sample](https://github.com/microsoft/Xbox-GDK-Samples/blob/main/Samples/Graphics/AMD_FSR/readme.md) · [AMD Xbox documentation](https://gpuopen.com/xbox/)

## Synthetic execution boundary

The Windows tool builds a project-owned x86-64 PE and lifts both fixture functions using BareMetalVI-iOS at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. Clang inserts basic-block checks into the generated guest units. The host translation unit has no instrumentation. A thread-local C supervisor owns the checkpoint budget and recovers from explicit stops using a C jump scope. The native iOS fixture uses upstream `crates/baremetal-recomp/src/rt_host.c` for RT_MULTI dispatch, raw imports, nested guest calls and thread context. After a stop it clears guest call-frame state before reusing the thread. This does not attempt to interrupt host I/O, recover from native signals or provide a general guest sandbox. The verified compiler pin and GPL attribution stay in place. [Clang instrumentation](https://clang.llvm.org/docs/SanitizerCoverage.html) · [Pinned BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3)

Windows runs the lifted C with a small host driver and passed eight cases twice. The cases cover direct return, loop exhaustion, invalid indirect dispatch, guest termination, CRT abort, default C++ termination, a nested import with a lifted loop and a direct call after recovery. The nested import also validates fifth and sixth Win64 stack arguments and reads an integer, double and guest pointer from a bounded eight-byte-slot argument list. Windows cross-linking separately checks the actual ARM64 objects for their budget-hook relocations. The signed iPhone run exercises the pinned RT_MULTI host in the app process.

### Remaining requirements for the real pair

| Group | Evidence and remaining work |
| --- | --- |
| Guest termination, three slots | Synthetic handlers return guest exit status to the supervisor. The invalid process handle returns failure with guest last-error 6. The current-process request, abort and default terminate paths never return to their synthetic guest caller. The real runtime still needs integration with complete module, callback, handle and lock ownership on all stop paths. |
| Secure CRT formatting, one slot | The checked formatter prototype reuses the pinned `host_posix/ucrt/{format,convert}.rs` print engine with bounded Win64 argument slots, string reads, field widths and output. Windows tests cover the existing UCRT reference cases and rejection of missing slots, unterminated strings and oversized fields. The real import still needs a writable guest destination, guest errno and invalid-parameter callbacks, and verification of the title's locale and option flags. |
| AMD64 unwind and SEH, five slots | Windows runs the exact pinned `native/seh/{context,unwind}.rs` on synthetic frames. A chained frame matches native `RtlVirtualUnwind`. A version-2 fixture checks restored RIP, RSP and RBX plus stack-bound rejection. Real ARM64 integration still needs guest image range validation, validated layout for output records, language-handler dispatch and safe continuation through lifted frames. |
| Real initialization | Both modules still require an execution session with a bounded stack, guest resource ownership and cooperative checks in their lifted code. The pinned host's `rt_trap` calls host `abort`, including when `rt_resume` cannot find a resumable frame. A production adapter must contain those paths and verify the recorded guest frame and landing pad before resuming. |

The checked walker wraps pinned `native/seh/unwind.rs::virtual_unwind` with image and stack slice validation and commits the candidate context only on success. Its caller supplies those slices. The iOS import adapter still needs registry-backed image and thread ranges, validated Win64 output pointers and nonvolatile context-pointer support. The dispatcher must validate language-handler data and implement disposition and continuation handling. The Windows comparison follows Microsoft's [x64 exception handling](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64) and [RtlVirtualUnwind contract](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlvirtualunwind).

Newer [BareMetalVI](https://github.com/BareMetalVI/BareMetalVI/tree/61a69be45fc45985b9d40f1ea3abcac7c7cfa174) retains the same frame-walker and CRT formatter sources. Its exception dispatcher still aborts or exits the host process in fatal cases. [VIvid](https://github.com/Deya012/VIvid/tree/5957122b9de041a0927707b840c85ecb964f6afd) provides a macOS SEH reference. [LARP](https://github.com/larp-more-better/larp-more-better/tree/8e9044a022072158ce0f7ff0b7ecd2151727cf10) uses Windows-native TLS handling. XCL source remained inaccessible. Public semantic references include [TerminateProcess](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess), [secure CRT formatting](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/vsprintf-s-vsprintf-s-l-vswprintf-s-vswprintf-s-l), and [AMD64 unwind layout](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64).

## Build and package privately

For a combined regression run, manually run **BareMetalVI AOT Subsystem CI** on the milestone branch with default inputs after publication. Download `MetalCity-generic-unsigned.ipa` and `metalcity-build-metadata.json` from **windows-ios-toolchain** and confirm the commit in the metadata. Use the same run's **title-boundary-windows-evidence** artifact for the two-image fixture, or build it locally. Use the generic app from the 0.4.20 milestone.

Run these commands from the repository root with the usual Visual Studio developer environment. The pair directory contains the local inspection build and the boundary directory contains the synthetic build. The final output must be a fresh path under `build/title-inspection`.

~~~powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:METALCITY_AOT_UPSTREAM = (Resolve-Path .\.external\research\BareMetalVI-iOS).Path
$env:CARGO_TARGET_DIR = (Resolve-Path .\build\loader-abi-v3\cargo).Path
$generic = '.\build\generic-full-title-0.4.20\MetalCity-generic-unsigned.ipa'
$pair = '.\build\title-inspection\full-title-pair-rechecked'
$boundary = '.\build\title-execution\controlled-trap-pair-0.4.20-final'
$ipa = '.\build\title-inspection\MetalCity-controlled-initialization-0.4.20-unsigned.ipa'
python .\tools\windows\title_boundary.py package $generic $pair $boundary $ipa
if ($LASTEXITCODE -ne 0) { throw 'Private IPA packaging failed' }
python -m zipfile -t $ipa
if ($LASTEXITCODE -ne 0) { throw 'IPA integrity check failed' }
~~~

For a fresh local synthetic framework, run `python .\tools\windows\title_boundary.py build .\build\title-execution\controlled-trap-pair-0.4.20-final` with an unused output directory. Both framework builds and the combined IPA are local artifacts. Preserve the generic input when repackaging.

## iPhone test

1. For a standalone SideStore test, sign and install the combined IPA and open MetalCity from the Home Screen. For a LiveContainer test, import it into the intended signed LiveContainer host and open it from there. Record which method you used. Memory samples describe the running process. See the [signing and memory guide](IOS_MEMORY_SIGNING.md).
2. Open **Diagnostics → CPU and System APIs → Run controlled DLL initialization diagnostic**. Run it twice without restarting.
3. Expect the **Synthetic ARM64 execution boundary** to report **9/9 PASS**, including the cross-module illegal-instruction trap and a subsequent direct call. The direct and nested loops should each report 256 checks. The paired inspection should report 54/63, 2/2 cross-module bindings, zero invalid slots and cleanup PASS. Both real initializers should report **BLOCKED**.
4. Return both complete diagnostic logs, app build, device model and iOS version, signing and launch method, and whether the UI stayed responsive. Keep the packager's output, Windows boundary log, generic build metadata, workflow link and any crash report available for diagnosis. Keep the local proprietary frameworks, IPA and detailed private reports off GitHub.
