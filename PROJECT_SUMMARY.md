# MetalCity iOS Project Summary

## Goal

The synthetic system API bridge passed on the base iPhone 17 with ten calls, checksum 394, complete cleanup and 11/11 host rejection checks. Its guest arena and handle table now support a separate file diagnostic that accepts 64-bit offsets and reads a synthetic test file from the selected external location. Windows verified native and lifted guest results with bounded caching. Physical guest SSD results remain pending. [System API bridge](docs/XBOX_SYSTEM_API_BRIDGE.md) · [Guest file I/O](docs/GUEST_FILE_IO.md)

The current direction is a reusable Xbox Series X|S compatibility runtime targeting newer iPhones with at least 8 GB of physical RAM. A generic IPA will be distributed through GitHub Releases. A Windows toolkit will prepare game-specific IPAs locally from user-owned files. Original assets stay on an external SSD, with on-device shader translation and an internal shader cache. Signed ARM64 modules will execute without JIT.

The proposed Windows pipeline identifies executable modules, recompiles x86-64 code using BareMetalVI-derived AOT tooling, links iOS ARM64 libraries with Clang and a Mach-O linker, and embeds libraries and versioned metadata in the generic IPA. The user signs and installs the result. The upstream output contract, runtime ABI and execution of Windows-generated libraries require verification.

GitHub will host source, synthetic fixtures, toolkit releases, generic iOS builds and tests. Game files, proprietary assets, game-specific compiled code and IPAs remain local. The installed runtime is intended to include the launcher, Xbox APIs, signed CPU modules, CPU support, RDNA2 compiler, Metal converter, graphics backend and cache management.

MetalCity remains the development name. A neutral public name may be selected before release. Preserve repository and bundle identifiers until a migration plan covers saves, caches and app identity.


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

[BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS) is the closest iPhone runtime reference. Its fork reports open-world rendering on one iPhone 17 Pro Max using Windows AOT lifting, PC-converted shader libraries and locally packed assets. The base iPhone, external SSD reads and on-device shader conversion are distinct MetalCity targets. See the [source audit](docs/BAREMETALVI_IOS_AUDIT.md).

## Technical shape and main blockers

The intended path would have to provide all of the following:

1. Read title data from a user-selected, security-scoped external SSD folder without copying the full title into app storage.
2. Execute Xbox x86-64 code on iPhone ARM64. iOS does not provide Rosetta 2, so the desktop projects' CPU execution paths do not transfer directly.
3. Implement the required Xbox system libraries and storage, input, audio, and synchronization behavior.
4. Translate D3D12.X calls and RDNA2 shaders to iOS Metal, including resource layout, synchronization, and residency.
5. Keep memory use, sustained GPU load, and thermals within iPhone and iOS process limits.

VIvid makes the AOT ARM64 route worth studying, but it does not settle whether generated title code can be translated and executed within a signed iOS app. That code-signing and execution path needs a small, game-independent proof. The CPU/runtime path and the D3D12.X-to-Metal path remain separate major projects; a launcher alone does not solve either one. Prioritize direct Metal research and add an intermediate graphics layer only if a concrete component needs it.

## Current prototype: SSD Probe

[SSD Probe](SSDProbe/README.md) provides device diagnostics. It selects a folder through Files, reads the largest non-empty file directly from the selected location, and reports sequential and scattered-read performance.

It also has a 30-second SSD test and a five-minute mixed CPU and Metal memory test. The mixed test targets up to 5 GiB across an SSD-read CPU cache and staged shared Metal buffers, with a small compute shader running on one buffer. Diagnostics include compute pass count and time, sampled minimum headroom, and current and peak iOS thermal state. The target uses app-limit headroom at test start with a 128 MiB planning margin above the 1 GiB reserve. It stops after two consecutive one-second samples below 1 GiB and checks the reserve again at completion. LiveContainer reports host-process memory, and termination can still happen between samples. This synthetic test measures storage and memory behavior; it does not emulate game assets, Xbox APIs, or a console renderer. The diagnostic changes need a successful GitHub build and device run before they are considered verified.

The app includes an ARM64-linked C probe, native Metal control, container detection, a translation boundary and a cache implementation. The translated GPU diagnostic uses the bundled synthetic GFX10 input. Persistent cache integration and cross-launch validation remain planned.

### iPhone 17 reference test baseline supplied by the user

Use the latest device log as the current native hardware baseline for the iPhone 17 test device. These results apply to that tested device and do not establish compatibility across newer iPhone models. The base iPhone 17 is the primary physical test device. Its approximately 6 GB measured process headroom is a device-specific observation. The five-minute mixed SSD + Metal test streamed about 10,280 MiB at 34.3 MiB/s, stabilized around 4.92â€“4.94 GB footprint with at least 1.06 GB sampled headroom, stayed thermally nominal, completed 160 compute passes, and reported 60 FPS. The bundled AOT C probe passed twice with repeatable checksums. Native Metal compute passed twice with all 64 values validated; this is a native MSL control, not RDNA2 translation. The separate 30-second SSD test streamed about 36.2 MiB/s at 60 FPS with zero Metal stress buffers. Two later five-minute starts have unknown outcomes because no completion/failure lines were recorded. Do not repeat these tests just to re-establish this baseline.

The macOS compiler probe passed synthetic shader tests and generated the selected 2,748-byte DXIL fixture. The device diagnostic subsequently passed the full translation and GPU readback path. See [compiler results](docs/RDNA2_COMPILER_PROBE.md) and [converter notes](docs/APPLE_METAL_CONVERTER.md).

## Build and storage constraints

The app can also be built locally on macOS with Xcode and XcodeGen; see [`docs/BUILDING_ON_MACOS.md`](docs/BUILDING_ON_MACOS.md). The primary build path is GitHub Actions on a hosted macOS runner, so the project does not require the developer to own a Mac. CI should validate compiler builds and synthetic DXIL fixtures, but production shader conversion and writes to the iPhone's internal app cache are intended to happen on the target device. CI success proves compilation and packaging, not installation or device compatibility. Signing requires an appropriate signing path and provisioning profile.

The current external-SSD path must use iOS document-picker access and security-scoped URLs, handle drive removal and lost access, and read data in place without silently copying the full title into app storage. A source folder on iPhone internal storage may be supported later through a separately designed file-access path. Throughput and power stability must be measured on the actual iPhone and SSD.

Keep title data, keys, and generated game assets out of the repository and CI artifacts. Review each reference project's license and third-party notices before reusing code.

## Development roadmap

1. **Persistent shader cache** — Store converted Metal libraries internally. Key entries by shader content, metadata, compiler and converter versions, options and target compatibility. Validate integrity and compatibility, invalidate stale entries and use atomic writes. Verify a disk hit after force-quit and relaunch with zero RDNA2 translation and DXIL conversion, then validate GPU output. Time pipeline creation separately. Investigate Metal binary archives later.
2. **Windows iOS toolchain proof** — Compile a synthetic C function using Windows-hosted Clang and Mach-O linking. Inspect ARM64 iOS platform metadata, dependencies and install names. Embed the dylib locally, sign it with the app and execute on iPhone without JIT. Document SDK acquisition and licensing.
3. **BareMetalVI AOT integration** — Audit compiler outputs and runtime ABI. Integrate x86-64 compilation using synthetic fixtures, guest register state, memory, imports and indirect calls. Verify execution on iPhone and record output size and memory.
4. **Generic IPA preparation** — Implement local injection and packaging with a versioned module manifest and ABI. Validate embedded dependencies and signing compatibility. Keep generic releases reusable and builds reproducible locally.
5. **Xbox runtime integration** — Implement required system APIs, guest memory, threading, synchronization and filesystem interfaces. Integrate D3D12.X command translation, Metal resource management and on-device shader compilation. Review licenses before reusing upstream components.
6. **External SSD game streaming** — Integrate security-scoped access, bounded asynchronous reads and asset caching. Handle permission loss and drive removal under simultaneous CPU and GPU load.
7. **Memory and performance** — Profile guest memory, Metal resources, compilation and streaming. Measure dynamic headroom, resource lifetimes, mip streaming and eviction on tested devices. Adapt asset caches, texture residency and streaming budgets to available process memory and Metal capabilities.
8. **First game boot** — Prepare and sign a local game-specific IPA, stream original assets from SSD, and record startup, rendering, input, audio and stability.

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
