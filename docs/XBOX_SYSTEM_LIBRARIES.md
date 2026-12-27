# Named system library imports

The typed title diagnostic allows exact Win32 API-set and symbol pairs for the performance counter, UTC file time, process ID, `malloc`, `calloc`, `free` and `strncmp`. The pinned BareMetalVI-iOS host supplies the semantic reference. The Windows loader and the lifted synthetic guest exercise the CRT names and successful call paths. Guest CRT errno, new-handler modes, wider memory integration and Xbox execution remain pending. Other API-set aliases require their own evidence. [Paired title verification](REAL_TITLE_COMPATIBILITY.md#dependency-and-crt-verification)

The first slice uses three real Win32 clock interfaces. The synthetic Win64 PE imports them by name from `KERNEL32.dll`. BareMetalVI-iOS recompiles the PE, and the checked MetalCity bridge maps the three IAT slots to typed host handlers. Xbox Series X|S title import tables and console-specific module aliases remain unverified.

| Import | Win64 ABI | Implemented behavior |
|---|---|---|
| `QueryPerformanceFrequency` | `BOOL (LARGE_INTEGER *)` | Writes the stable 1 GHz frequency to a checked guest output slot and returns 1. |
| `QueryPerformanceCounter` | `BOOL (LARGE_INTEGER *)` | Writes elapsed monotonic nanoseconds since diagnostic initialization and returns 1. |
| `GetTickCount64` | `ULONGLONG (void)` | Returns milliseconds projected from the same clock, matching the upstream HLE model. |

The bridge maps the guest address only to the fixture's approved 8-byte writable stack slot for each API. Null and misaligned or out-of-slot destinations return 0 under the adapter's safety contract. Native Windows tests use valid pointers only. The fixture checks frequency, counter and tick monotonicity and two negative calls. The loader rejects unknown DLLs, unknown names, ordinal imports, duplicates and unexpected call sites. At runtime, an unknown dispatch token or invalid frame traps. The fixture owns no file handles or dynamic guest allocations. The bridge clears its run state on exit. ABI v1 of this separate framework adds a clock callback and report. Existing runtime ABI versions retain their contracts.

## Upstream and limits

- BareMetalVI-iOS at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, GPL-3.0-or-later, supplies the actual generated code and runtime. In `crates/baremetal-hle/src/host_posix.rs`, the three clock exports are registered in the Kernel32 handler. `crates/baremetal-gpu/src/clock.rs` supplies the 1 GHz counter, monotonic origin and millisecond conversion. `crates/baremetal-recomp/src/rt_host.c` supplies the generated import dispatch model. MetalCity adapts the clock behavior in C because upstream writes directly through title pointers and the clock is embedded in the Rust GPU crate. The adapter instead uses the app's monotonic clock callback and a checked AOT stack. Preserve the upstream notices and pinned source for derivative builds. [Pinned iOS fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3)
- The fork's `host_posix.rs` memory, handle, thread and synchronization exports depend on host-native address management, the TEB, and its own handle/thread registry. `host_posix/files.rs` accepts native pointers in file operations. These paths need an ABI and ownership adapter before reuse. MetalCity continues to use its checked arena, typed file handles and in-place SSD reads for file diagnostics.
- The original BareMetalVI repository and the pinned ancestor `36930a80903423245552408fea77ebf63c233739` are research references. The ancestor contains the HLE, PE, runtime and loader crates. The existing source audit records the fork relationship. No newer upstream revision is required by this build. [Original upstream](https://github.com/BareMetalVI/BareMetalVI) · [Source audit](BAREMETALVI_IOS_AUDIT.md)
- The Microsoft references specify Windows timing semantics. The public GDK repositories provide context and samples. They do not establish that a specific Xbox title imports these exact DLL and symbol names. The diagnostic uses a per-run time origin. System uptime, suspend behavior, slowdown settings, thread-local last-error effects and other Kernel32 exports are outside this fixture. [Windows performance counters](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps) · [GetTickCount64](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-gettickcount64) · [Public GDK](https://github.com/microsoft/GDK) · [Xbox GDK samples](https://github.com/microsoft/Xbox-GDK-Samples)

## Build and verification

**WINDOWS VERIFIED** — The native PE passed against Windows Kernel32. The lifted guest passed twice with all seven calls, two pointer rejections and the unknown-token check. Windows built and inspected the iOS ARM64 framework. **LOCALLY VALIDATED** — The Python suite checks import allowlisting and packaging with a synthetic app.

**CI VERIFIED** — Both jobs passed at `67f2fa8`. The Windows manifest and the local packager reported the same unsigned framework hash. [Actions run 51943108048](https://github.com/Fatber4/metalcity-ios/actions/runs/51943108048)

**DEVICE VERIFIED** — The iPhone 17 loaded the framework and resolved both exports on two runs. Each run passed 7/7 named calls, reported a 1 GHz frequency and nondecreasing counter and tick values, rejected 2/2 invalid destinations and 1/1 unknown tokens, and returned zero guest and runtime status. Execution took 0.035–0.052 ms. Footprint held at 27.5 MB during the first run and 29.4 MB during the second, with 3.27 GB of reported headroom in each. Both tick samples fell in the same millisecond. Windows additionally verified nonzero tick transitions with a controlled clock.

Xbox title import names, aliases and console-specific semantics remain pending. The device result covers the synthetic Win32 clock fixture.

Run **Guest SSD I/O CI** with its default settings. Use the same-commit `windows-ios-toolchain` generic IPA and place it in `build/windows-xbox-clock`. CI uploads text and JSON evidence. The Windows framework is packaged locally.

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-fixture.ps1 -XboxClockFixture -OutputDir build/windows-xbox-clock
python .\tools\windows\aot_xbox_clock.py package .\build\windows-xbox-clock\MetalCity-generic-unsigned.ipa .\build\windows-xbox-clock\metalcity_xbox_clock.dylib .\build\windows-xbox-clock\xbox-clock-manifest.json .\build\windows-xbox-clock\MetalCity-xbox-clock-unsigned.ipa
```

Install the output through **SideStore → My Apps → +**, launch from the Home Screen, and open **CPU Toolchain → Run Xbox system library test**. Run twice. Expect seven dispatches, a 1 GHz frequency, nondecreasing counter and tick values, two invalid guest destinations, one unknown-token check and guest/runtime status zero. For an issue, include the full **Copy log**, Actions link, `xbox-clock-build.log`, `xbox-clock-manifest.json`, `xbox-clock-macho.txt` and packager output. Test the previous synthetic system bridge using its separately packaged framework when checking the older runtime.

## HLE integration

The pinned BareMetalVI-iOS host supplies the thread context and image registry used by the new adapters. The [paired HLE diagnostic](REAL_TITLE_COMPATIBILITY.md#hle-integration) adds thread identity, last-error get and set, the current-process pseudo handle, and checked image-base lookup. The Windows test runs the five named imports from a native and a lifted synthetic PE. The real DLL diagnostic checks binding without dispatching guest code.

The [next system services batch](REAL_TITLE_COMPATIBILITY.md#shared-system-services) adapts the upstream synchronized list implementation and bounded narrow string copy. All three list operations share the same header layout and lock. Guest CRT errno, invalid-parameter callbacks and native access to the HLE list header remain unsupported.

The [runtime binding report](REAL_TITLE_COMPATIBILITY.md#runtime-binding-report) adds queries of registered DLLs and direct exports, immutable Win64 function-table lookup, the guest CPU feature policy, and bounded CRT initializer tables. The [next batch](REAL_TITLE_COMPATIBILITY.md#final-system-import-integration) retains prepared images, adds explicit FLS cleanup, provides critical-section ownership, and drains owned CRT exit tables. Loading new images, thread exit notifications and guest exception dispatch still require runtime integration.

The [controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md) reports 54/63 real imports. The nine open slots cover guest termination, secure CRT formatting, and AMD64 exception handling. The checked frame walker and the synthetic guest stop tests are prerequisites for binding those services.

The [synthetic supervisor](CONTROLLED_DLL_INITIALIZATION.md) exercises the current-process termination contract and default CRT abort paths within a controlled guest. Those providers remain unavailable in real DLL inspection.

## Changed files

- Created `tools/windows/aot_xbox_clock.py`, `tools/windows/test_aot_xbox_clock.py`, `tools/windows/fixtures/xbox_clock.s`, `tools/windows/fixtures/xbox_clock_bridge.c`, `SSDProbe/Sources/XboxClockABI.h`, `SSDProbe/Sources/XboxClockDiagnostic.swift` and this guide.
- Updated the Windows builder, Guest SSD I/O CI, iOS bridging header and `ContentView.swift`. The updated `GuestSSDFileTests.swift` checks descriptor cleanup and reopening with new data. The streaming guide records recoverability evidence and device steps. The README, project summary and earlier AOT and bridge guides link here.
