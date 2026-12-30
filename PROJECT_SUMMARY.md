# MetalCity iOS Project Summary

## Goal

The synthetic system API bridge passed on the base iPhone 17 with ten calls, checksum 394, complete cleanup and 11/11 host rejection checks. Its guest arena and handle table now support a separate file diagnostic that accepts 64-bit offsets and reads a synthetic test file from the selected external location. Windows verified native and lifted guest results with bounded caching. The iPhone 17 verified in-place large-file reads, cancellation, disconnect cleanup and reconnect recovery. [System API bridge](docs/XBOX_SYSTEM_API_BRIDGE.md) · [Guest file I/O](docs/GUEST_FILE_IO.md)

The current direction is a reusable Xbox Series X|S compatibility runtime targeting newer iPhones with at least 8 GB of physical RAM. A generic IPA will be distributed through GitHub Releases. A Windows toolkit will prepare game-specific IPAs locally from user-owned files. Original assets stay on an external SSD, with on-device shader translation and an internal shader cache. Signed ARM64 modules will execute without JIT.

The proposed Windows pipeline identifies executable modules, recompiles x86-64 code using BareMetalVI-derived AOT tooling, links iOS ARM64 libraries with Clang and a Mach-O linker, and embeds libraries and versioned metadata in the generic IPA. The user signs and installs the result. The synthetic Windows-to-iOS build, local signing and ARM64 execution path are device verified through ABI v3.

GitHub will host source, synthetic fixtures, toolkit releases, generic iOS builds and tests. Game files, proprietary assets, game-specific compiled code and IPAs remain local. The installed runtime is intended to include the launcher, Xbox APIs, signed CPU modules, CPU support, RDNA2 compiler, Metal converter, graphics backend and cache management.

MetalCity iOS remains the development name. A neutral public name may be selected before release. Preserve repository and bundle identifiers until a migration plan covers saves, caches and app identity.


The runtime has not yet booted an Xbox game.

## Target devices

Target newer iPhones with at least 8 GB of physical RAM. The base iPhone 17 is the primary debugging and profiling device. Its measured process headroom of approximately 6 GB provides a constrained test baseline.

Measure available process memory and Metal capabilities at runtime. Adapt asset caches, texture residency and streaming budgets to those measurements. Higher-memory devices use the same runtime with larger budgets where appropriate. Record compatibility through actual device testing, since physical RAM alone does not guarantee support.

Future work may extend support to additional iPhones and Apple Silicon Macs through a shared Metal-based runtime. Reuse portable compiler, Metal, CPU runtime and cache components where practical. Keep document-picker access, app lifecycle and other iOS integration separate from macOS application integration. Each platform needs its own OS, GPU and runtime validation.

## Relevant projects

Research checked on 2026-12-25. These projects serve different roles; none is a ready-made iPhone runtime.

### Metal and Apple-platform direction

[BareMetalVI](https://github.com/BareMetalVI/BareMetalVI) supplies the selected `baremetal-shader` GFX10-to-DXIL compiler. Its Metal host is macOS-specific. MetalCity iOS selects GPL-3.0-only in [`LICENSE`](LICENSE); transitive dependency and distribution review remains open. The pinned upstream suite previously passed 670 tests with 3 ignored and emitted 31 structurally valid DXIL containers. Its isolated iOS ARM64 crate build is CI verified. The new C ABI adapter and app diagnostic are implemented, and four bridge tests passed locally on Windows in a reduced upstream workspace. The device and simulator static-library builds and app linkage passed in Shader Subsystem CI. See [translator research](docs/RDNA2_TRANSLATOR_RESEARCH.md) and [compiler probe results](docs/RDNA2_COMPILER_PROBE.md).

[VIvid](https://github.com/Deya012/VIvid) is now the closest end-to-end architecture reference. Its README describes a native macOS process, an x86-64-to-ARM64 ahead-of-time path, roughly 1,000 Windows/Xbox system functions reimplemented in Rust, and direct D3D12.X-to-Metal rendering through Apple's Metal Shader Converter. Its macOS launcher and run logs may also inform our app workflow. The project is still macOS-only and explicitly says it is not playable: it reaches the prologue, reports about 1â€“3 FPS in the world, and estimates shader translation at about 97%, with 636 shaders still refused. Stability and memory work remain open. These status figures are project-reported, not independent benchmarks. It is GPL-3.0 and credits work from VIctory and earlier macOS ports; inspect its license and full credits before reusing code.

[MetalVI](https://github.com/Aoody743/MetalVI) remains a useful Apple/Metal architecture reference. It documents a direct D3D12.X and RDNA2 shader path to a custom Metal backend with unified memory, while its current host still uses Wine and Rosetta 2 on macOS. Its roadmap puts iPad and iPhone after a native host and ARM64 game-code path. VIvid is currently the more relevant reference for the native-host and AOT direction; MetalVI remains useful for its GPU backend and test design. Neither is an iOS port that can be dropped into MetalCity iOS.

### Xbox Series runtime references

[larp-more-better](https://github.com/larp-more-better/larp-more-better) is a general-purpose Windows x64 Xbox Series GDK compatibility and translation runtime. Its loader, console-library implementations, D3D12 translation, shader compiler, and cache are useful technical references. It does not target iOS. Its repository is GPL-3.0; review the license and third-party notices before reusing code.

[XCL](https://github.com/xcl-dev/xcl) is an independent Xbox Series GDK-to-Windows compatibility layer. Its system-library and RDNA2 shader translation work provides a useful comparison with LARP and MetalVI. It is Windows-only and does not provide an iOS CPU or Metal path. Check its current repository license before considering code reuse.

### Launcher reference

[Americas Launcher](https://github.com/isaac-btw/AmericasLauncher) is the strongest GTA VI desktop-launcher reference found for runner setup: it installs, updates, builds, and launches multiple Xbox Series compatibility runners and exposes runner-specific settings and logs. The primary project targets Windows; its README points to separate community Linux and macOS versions. It is a frontend, not a translation layer, and none of these desktop paths provides an iPhone runtime. Use it to inform a future MetalCity iOS launcherâ€™s runner setup and diagnostics, not as a runtime dependency.

[BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS) is the closest iPhone runtime reference. Its fork reports open-world rendering on one iPhone 17 Pro Max using Windows AOT lifting, PC-converted shader libraries and locally packed assets. The base iPhone, external SSD reads and on-device shader conversion are distinct MetalCity iOS targets. See the [source audit](docs/BAREMETALVI_IOS_AUDIT.md).

## Technical shape and main blockers

The intended path would have to provide all of the following:

1. Read title data from a user-selected, security-scoped external SSD folder without copying the full title into app storage.
2. Execute Xbox x86-64 code on iPhone ARM64. iOS does not provide Rosetta 2, so the desktop projects' CPU execution paths do not transfer directly.
3. Implement the required Xbox system libraries and storage, input, audio, and synchronization behavior.
4. Translate D3D12.X calls and RDNA2 shaders to iOS Metal, including resource layout, synchronization, and residency.
5. Keep memory use, sustained GPU load, and thermals within iPhone and iOS process limits.

VIvid makes the AOT ARM64 route worth studying, but it does not settle whether generated title code can be translated and executed within a signed iOS app. That code-signing and execution path needs a small, game-independent proof. The CPU/runtime path and the D3D12.X-to-Metal path remain separate major projects; a launcher alone does not solve either one. Prioritize direct Metal research and add an intermediate graphics layer only if a concrete component needs it.

## Consolidated roadmap

The loader research branch now traces bounded local forwarder chains and feeds the existing synthetic ABI v3 build a static import preflight. Commercial bindings, initialization, exception handling and TLS execution remain unverified. [Resolver documentation](docs/REAL_TITLE_COMPATIBILITY.md)

Local main includes the verified launcher, AOT fixtures, on-device shader compiler and cache, and prepared SSD runtime through `1bc3b2e`. Prepared streaming passed 512/512 checksums in Quick and 16,791/16,791 in Sustained on iPhone 17. Cancellation released resources. The user confirmed physical disconnect and the recovery retry passed. The disconnect error and reauthorization details remain undocumented.

The 0.4.9 paired DLL diagnostic passed twice on iPhone 17 with 8/22 primary and 7/41 dependency bindings, 209/209 combined relocations and zero live allocations or handles. Two cross-module targets passed. Guest initialization and commercial title execution remain pending. [Method and measurements](docs/REAL_TITLE_COMPATIBILITY.md#dependency-and-crt-verification)

The iPhone 17 passed all eight synthetic execution-boundary cases and confirmed 54/63 paired bindings, zero invalid bindings and clean teardown. The initialization preflight reports attach order, memory headroom and remaining prerequisites. Real initializer calls still require nine imports and a bounded execution session for the real pair. The Game Library uses measured headroom to choose a cache size for the prepared SSD fixture. [Paired runtime subsystem integration](docs/REAL_TITLE_COMPATIBILITY.md#paired-runtime-subsystem-integration)

Full-title preparation uses the pinned Windows lifter, cached per-unit compilation and one shared RT_MULTI library. The 0.4.18 device preflight passed header checks for 16 modules and the shared runtime. Windows subsequently linked all 18 inventoried modules and verified the complete inspection archive against its binary digests. The private manifest captures the selected entry point, static dependencies, relocation counts, TLS and exception metadata. Runtime registration and startup remain pending. [Full-title preparation guide](docs/FULL_TITLE_AOT.md)

On iPhone 17, 0.4.23 (100) bound 63/63 imports and ran real VCRuntime and FidelityFX attach and detach with zero live resources after cleanup. The 0.4.24 Windows run checked 75/75 imports and attached and detached VCRuntime140_1 in a separate pair with VCRuntime. The full-title audit validated three static TLS plans and identified two callbacks on the main executable. The combined device diagnostic runs the SSD identity preflight and the selected paired lifecycle in one pass. [Controlled initialization guide](docs/CONTROLLED_DLL_INITIALIZATION.md)

In 0.4.25, the Windows shared runtime registered and relocated all seven reachable DLLs, bound 323/599 ordinary imports, and ran VCRuntime140, VCRuntime140_1, and FidelityFX attach and reverse detach twice. It installed two real static TLS blocks and completed cleanup with zero live resources. The main executable and the four DLLs with unresolved imports remain gated. [Shared startup results](docs/FULL_TITLE_AOT.md#shared-guarded-dll-startup-0425)

In 0.4.26, the checked Windows reference registered all eight reachable images. The main executable contributed 598,282 relocations, 271/587 live bindings and a third static TLS block. The combined session bound 595/1,186 imports and ran the same three DLL lifecycles twice with zero live resources at teardown. The Windows toolchain linked a 20.5 MiB ARM64 framework containing three guarded main executable roots. Execution of those roots and iPhone verification are pending. [Process preflight results](docs/FULL_TITLE_AOT.md#shared-guarded-process-preflight-0426)

On iPhone 17, the 0.4.27 shared process registered all eight reachable images, verified 598,282 executable relocations, bound 620/1,186 imports, and attached and detached three DLLs. Cleanup reached zero live allocations and slots. Peak sampled footprint was 778.8 MB with at least 5.24 GB sampled headroom. The real TLS callbacks and executable entry remained gated. [Shared startup services](docs/FULL_TITLE_AOT.md#shared-startup-services-0427)

The 0.4.28 Windows runtime passed 659/1,186 live bindings, including 294/587 for the executable. It adds binary read streams and file descriptors over the selected SSD, checked CRT allocation failure callbacks, and a guest priority boost setting. The combined diagnostic probes both Win32 and CRT access and logs the executable copy and planned guest image backing separately. Bink still requires the title's checked XMem allocator hooks. [Shared CRT and process services](docs/FULL_TITLE_AOT.md#shared-crt-and-process-services-0428)

The reported 0.4.28 iPhone 17 run matched the 659/1,186 Windows binding count, passed the combined Win32 and CRT SSD probe, and repeated the same three DLL lifecycles with zero live guest allocations or slots. Peak sampled footprint was 498.5 MB with 5.51 GB minimum sampled headroom. The real TLS callbacks and executable entry remained gated. [Device measurements](docs/FULL_TITLE_AOT.md#shared-crt-and-process-services-0428)

The 0.4.29 shared runtime adds buffered binary writes in private scratch storage, checked CRT invalid-parameter and shutdown callbacks, and controls for the active guest thread. Windows matched 688/1,186 bindings and passed both storage probes. The executable's checked slice now includes both XMem hook wrappers and their immediate direct callees. The allocator hooks, new thread creation, four remaining reachable DLL startup paths and the main executable entry remain gated. [0.4.29 runtime results](docs/FULL_TITLE_AOT.md#private-crt-scratch-and-checked-allocator-preparation-0429)

The 0.4.30 runtime adds checked CRT formatting and secure strings, versioned root-signature serialization with a guest-owned blob, and XMem queries for registered regions. Windows verified 705/1,186 live bindings, the rebased allocator table and a 10-function checked executable slice. Peak Windows working set fell to 258.3 MiB with zero-initialized PE backing. The allocator callbacks, new guest threads and main executable entry still require additional runtime work. [0.4.30 runtime results](docs/FULL_TITLE_AOT.md#checked-formatting-graphics-and-xmem-services-0430)

The 0.4.31 runtime adds bounded exclusive locks and condition waits, checked debug output, secure tokenization and Windows-width integer conversions. XboxBvhBuilder binds all 57 imports. Its attach depends on MSVCP140, which still needs guest thread creation and CRT services. The same three DLLs remain the verified initialization set. [0.4.31 runtime results](docs/FULL_TITLE_AOT.md#shared-synchronization-and-crt-services-0431)

The 0.4.32 diagnostic starts synthetic Win64 workers with separate guest stacks, TEBs, TLS and execution scopes, then cancels or joins them before clearing the image registry. The runtime also expands the checked allocator-wrapper slice and adds C-locale conversion and math. The commercial startup gates still require verified allocator targets and integration of the worker lifecycle with process-owned services. [0.4.32 runtime results](docs/FULL_TITLE_AOT.md#supervised-workers-and-crt-services-0432)

The 0.4.33 diagnostic exercises thread handles from lifted code and verifies thread notifications, FLS destruction, and image retention through worker join. The shared runtime adds prepared-module reference operations and handles a headless CRT assertion within the guest boundary. [0.4.33 runtime results](docs/FULL_TITLE_AOT.md#worker-teardown-and-module-lifetime-0433)

The 0.4.34 runtime adds process-owned unnamed events, standard CRT streams, C-locale data and locking, and checked quick-exit callbacks. The private Windows startup trace records the first unresolved import a selected DLL reaches. Bink's guarded Windows attach and detach both returned 1. The original executable's allocator descriptors point to the existing default heap imports in the initial image. Title heap ownership and redirected hook targets still need runtime verification. [0.4.34 runtime results](docs/FULL_TITLE_AOT.md#shared-events-and-guarded-dll-traces-0434)

Windows runs eight synthetic lifted execution cases that exercise cooperative loop budgets, invalid dispatch and guest-only termination. The corresponding ARM64 framework awaits signed device execution. [Controlled initialization diagnostic](docs/CONTROLLED_DLL_INITIALIZATION.md)

## Launcher and diagnostics

The pinned synthetic RT_MULTI diagnostic passed repeated iPhone sessions with native-matching results and zero reported live allocations or handles. The iPhone 17 verified registration, 17 relocations, 22 inspected imports and 60 function mappings for one locally prepared DLL. ABI 2 bound one import in two device runs, with 21 unresolved and zero live allocations or handles. [Typed import verification](docs/REAL_TITLE_COMPATIBILITY.md#typed-import-verification)

The next local framework prepares four bindings. Three new bounded providers cover the performance counter, UTC file time and process ID. Windows verified their callback behavior with synthetic inputs. The updated framework awaits a device binding run.

The upstream runtime diagnostic links two synthetic PE lifts with the pinned BareMetalVI-iOS RT_MULTI host. Windows checked the native reference and the ARM64 framework structure. The signed iPhone test will compare the lifted outputs and report registration, relocation, dispatch, context and cleanup results. [Runtime acceptance procedure](docs/BAREMETALVI_AOT.md#upstream-runtime-diagnostic)

Prepared streaming is implemented in Game Library through the signed large-stream framework, schema 3 manifest, and existing named guest file service. Windows verified the lifted guest against deterministic and sparse data above 4 GiB. The iPhone 17 passed the prepared Quick and Sustained runs with complete cleanup. [Prepared streaming milestone](docs/PREPARED_GAME_STREAMING.md)

The prepared-runtime milestone puts the verified Guest SSD fixture behind Game Library validation and a synthetic launch action. It checks the bundled preparation manifest and the selected folder, then reuses the AOT loader, live ABI checks and bounded file service. Windows verified the lifted fixture and failure cleanup. The base iPhone 17 on iOS 27.3, installed through SideStore, passed the prepared synthetic launch twice. Saved folder access failed once and passed after reauthorization. The 12,296-byte fixture does not establish large-asset streaming through this launch path or real title compatibility. [Prepared runtime contract](docs/PREPARED_GAME_RUNTIME.md)

The [MetalCity iOS launcher](docs/LAUNCHER.md) registers game folders and reports preparation requirements. [SSD Probe](SSDProbe/README.md) is available under Diagnostics. It selects a folder through Files, reads the largest non-empty file directly from the selected location, and reports sequential and scattered-read performance.

It also has a 30-second SSD test and a five-minute mixed CPU and Metal memory test. The mixed test targets up to 5 GiB across an SSD-read CPU cache and staged shared Metal buffers, with a small compute shader running on one buffer. Diagnostics include compute pass count and time, sampled minimum headroom, and current and peak iOS thermal state. The target uses app-limit headroom at test start with a 128 MiB planning margin above the 1 GiB reserve. It stops after two consecutive one-second samples below 1 GiB and checks the reserve again at completion. LiveContainer reports host-process memory, and termination can still happen between samples. This synthetic test measures storage and memory behavior; it does not emulate game assets, Xbox APIs, or a console renderer. The diagnostic changes need a successful GitHub build and device run before they are considered verified.

The app includes an ARM64-linked C probe, native Metal control, container detection, a translation boundary and a cache implementation. The translated GPU diagnostic uses the bundled synthetic GFX10 input. The device verified a persistent cache hit after relaunch with no compiler or converter calls.

### iPhone 17 reference test baseline supplied by the user

Use the latest device log as the current native hardware baseline for the iPhone 17 test device. These results apply to that tested device and do not establish compatibility across newer iPhone models. The base iPhone 17 is the primary physical test device. Its approximately 6 GB measured process headroom is a device-specific observation. The five-minute mixed SSD + Metal test streamed about 10,280 MiB at 34.3 MiB/s, stabilized around 4.92â€“4.94 GB footprint with at least 1.06 GB sampled headroom, stayed thermally nominal, completed 160 compute passes, and reported 60 FPS. The bundled AOT C probe passed twice with repeatable checksums. Native Metal compute passed twice with all 64 values validated; this is a native MSL control, not RDNA2 translation. The separate 30-second SSD test streamed about 36.2 MiB/s at 60 FPS with zero Metal stress buffers. Two later five-minute starts have unknown outcomes because no completion/failure lines were recorded. Do not repeat these tests just to re-establish this baseline.

The macOS compiler probe passed synthetic shader tests and generated the selected 2,748-byte DXIL fixture. The device diagnostic subsequently passed the full translation and GPU readback path. See [compiler results](docs/RDNA2_COMPILER_PROBE.md) and [converter notes](docs/APPLE_METAL_CONVERTER.md).

## Build and storage constraints

The app can also be built locally on macOS with Xcode and XcodeGen; see [`docs/BUILDING_ON_MACOS.md`](docs/BUILDING_ON_MACOS.md). The primary build path is GitHub Actions on a hosted macOS runner, so the project does not require the developer to own a Mac. CI should validate compiler builds and synthetic DXIL fixtures, but production shader conversion and writes to the iPhone's internal app cache are intended to happen on the target device. CI success proves compilation and packaging, not installation or device compatibility. Signing requires an appropriate signing path and provisioning profile.

The current external-SSD path must use iOS document-picker access and security-scoped URLs, handle drive removal and lost access, and read data in place without silently copying the full title into app storage. A source folder on iPhone internal storage may be supported later through a separately designed file-access path. Throughput and power stability must be measured on the actual iPhone and SSD.

Keep title data, keys, and generated game assets out of the repository and CI artifacts. Review each reference project's license and third-party notices before reusing code.

## Development roadmap

1. **Integrated baseline**. The synthetic CPU runtime, shader cache, system API bridge and external SSD diagnostics are consolidated locally.
2. **Launcher**. Validate Home, folder registration, persisted access and Diagnostics on iPhone.
3. **Xbox system APIs**. Identify actual Xbox title imports and expand system services. Three named Win32 clock APIs passed the synthetic iPhone diagnostic. [Clock verification](docs/XBOX_SYSTEM_LIBRARIES.md)
4. **Graphics**. Integrate D3D12.X command and resource handling and validate guest rendering on Metal.
5. **Storage and memory**. Integrate on-demand asset streaming and adapt cache, residency and eviction budgets to measured device limits.
6. **Title startup and playability**. Define the prepared manifest and module ABI, validate guest startup, then measure rendering, input, audio and stability before widening compatibility.
7. **Platform research**. Evaluate Xbox One and Apple Silicon Mac support separately.

### Future Xbox One research

A separate branch may investigate [Utsuro](https://github.com/Leviidev/Utsuro) and [BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS), Xbox One executable compatibility, GCN and DXBC-to-MSL translation, D3D11.X and D3D12.X differences, and older system APIs. CPU AOT, launcher, memory, SSD access and packaging may be shared.

### Verified shader progress

The persistent library cache passed its cold-run write and fresh-process disk hit on the base iPhone 17 under LiveContainer via SideStore on iOS 27.3. The warm run matched the cold library SHA-256, reported zero compiler and converter invocations, and validated all 512 GPU outputs and their guards. CI commit `89778d1` passed 19 simulator tests and built the converter-enabled IPA. [Cache procedure and results](docs/APPLE_METAL_CONVERTER.md#persistent-library-cache)

The Windows iOS toolchain milestone passed. Windows Clang and LLD 21.1.8 built the synthetic ARM64 library, and the local packager embedded it in the generic IPA. On the base iPhone 17 running iOS 27.3, the app installed directly through SideStore and passed all five checks after a Home Screen launch. [Toolchain verification and device procedure](docs/WINDOWS_AOT_TOOLCHAIN.md)

The BareMetalVI ABI v1 fixture passed 134 Windows comparisons and all six signed execution cases on the base iPhone 17 running iOS 27.3. ABI v2 passed 24 native Windows comparisons and all eight signed iPhone cases. The recompiled code read relocated PE data, resolved two allowed indirect guest targets through the generated function table, called a typed Win64 import, and passed the rejection cases. The device logged a 25.4 MB process footprint both before and after the diagnostic. [BareMetalVI AOT runtime](docs/BAREMETALVI_AOT.md)

ABI v3 adds a synthetic EXE-to-DLL named import. Both PEs lift independently and share a single ARM64 framework with separate guest address ranges. Eight native Windows comparisons and nine rejection cases passed. The signed iPhone 17 diagnostic passed 10/10 on iOS 27.3, including two cross-module calls and returns and DLL-owned relocated data reads. [Cross-module architecture and acceptance test](docs/BAREMETALVI_AOT.md#abi-v3-cross-module-fixture)

The base iPhone 17 translated the bundled synthetic GFX10 fixture to DXIL and Metal and validated GPU output in 3/3 iterations. All 1,536 values matched across 24 dispatches, with guards intact. Total runtime was 94.82 ms. Conversion took 8.47 ms, 0.93 ms and 0.79 ms within one process. First pipeline creation took 61.70 ms. Footprint rose from 27.4 MB to 42.7 MB after cleanup, with at least 5.96 GB sampled headroom.


## Project links

- [BareMetalVI RDNA2 compiler candidate](https://github.com/BareMetalVI/BareMetalVI)
- [Translator comparison and integration research](docs/TRANSLATOR_COMPARISON.md)
- [Apple converter constraints](docs/APPLE_METAL_CONVERTER.md)
- [iOS compatibility assessment](docs/IOS_COMPATIBILITY.md)
- [License review](docs/TRANSLATOR_LICENSES.md)
- [MetalVI repository and architecture](https://github.com/Aoody743/MetalVI)
- [VIvid repository, architecture, and roadmap](https://github.com/Deya012/VIvid)
- [larp-more-better repository and license](https://github.com/larp-more-better/larp-more-better)
- [XCL repository](https://github.com/xcl-dev/xcl)
- [Americas Launcher repository and license](https://github.com/isaac-btw/AmericasLauncher)
- [Apple: Providing access to directories](https://developer.apple.com/documentation/uikit/providing-access-to-directories)
- [Apple Metal Shader Converter](https://developer.apple.com/metal/shader-converter/)
- [Apple: External storage devices on iPhone](https://support.apple.com/en-euro/guide/iphone/iph95baac91f/ios)
- [GitHub-hosted macOS runners](https://docs.github.com/en/actions/using-github-hosted-runners/about-github-hosted-runners)


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](docs/GUEST_LARGE_FILE_STREAMING.md)


The Xbox system-library fixture exercises three named Kernel32 timing APIs with the pinned BareMetalVI-iOS recompiler. [Named system library imports](docs/XBOX_SYSTEM_LIBRARIES.md)
