# MetalCity iOS Project Summary

## Goal

MetalCity iOS is a research project investigating whether an Xbox Series X|S title could run locally on newer iPhone models through an iOS compatibility layer. iPhone 17 is the current reference test device, not the only target. The current storage goal is to read large title files directly from a user-selected external SSD. Reading game files already stored on iPhone internal storage may be considered as a later supported option; it is not part of the current milestone. The IPA should contain the launcher and essential runtime components, not a full copy of the title.

This is a long-term feasibility goal. MetalCity iOS does not currently run Xbox games or GTA VI.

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

[SSD Probe](SSDProbe/README.md) is the current device-testing milestone. It selects a folder through the iOS Files picker, reads the largest non-empty file directly from the selected location, and reports sequential and scattered-read performance.

It also has a 30-second SSD test and a five-minute mixed CPU and Metal memory test. The mixed test targets up to 5 GiB across an SSD-read CPU cache and staged shared Metal buffers, with a small compute shader running on one buffer. Diagnostics include compute pass count and time, sampled minimum headroom, and current and peak iOS thermal state. The target uses app-limit headroom at test start with a 128 MiB planning margin above the 1 GiB reserve. It stops after two consecutive one-second samples below 1 GiB and checks the reserve again at completion. LiveContainer reports host-process memory, and termination can still happen between samples. This synthetic test measures storage and memory behavior; it does not emulate game assets, Xbox APIs, or a console renderer. The diagnostic changes need a successful GitHub build and device run before they are considered verified.

The app also contains an ARM64-linked C execution probe, a native MSL compute baseline with readback validation, a DXBC/DXIL container detector, a translation service boundary, and a bounded persistent shader cache. The new Shader Lab button calls the linked BareMetalVI adapter on a bundled synthetic GFX10 compute input and checks the emitted DXIL container. The 28-byte test input compiled on the iPhone 17 reference device in 2.52 ms and produced 2,748 bytes matching the host reference SHA-256. The target runtime path adds Apple's converter in-process, Metal library loading, dispatch/readback, and persistence in the target iPhone's internal app cache. The native MSL check is a separate control.

### iPhone 17 reference test baseline supplied by the user

Use the latest device log as the current native hardware baseline for the iPhone 17 test device. These results apply to that tested device and do not establish compatibility across newer iPhone models. The overall target is newer iPhones, with device/API feature checks and hardware validation for each supported model. The five-minute mixed SSD + Metal test streamed about 10,280 MiB at 34.3 MiB/s, stabilized around 4.92â€“4.94 GB footprint with at least 1.06 GB sampled headroom, stayed thermally nominal, completed 160 compute passes, and reported 60 FPS. The bundled AOT C probe passed twice with repeatable checksums. Native Metal compute passed twice with all 64 values validated; this is a native MSL control, not RDNA2 translation. The separate 30-second SSD test streamed about 36.2 MiB/s at 60 FPS with zero Metal stress buffers. Two later five-minute starts have unknown outcomes because no completion/failure lines were recorded. Do not repeat these tests just to re-establish this baseline.

The prior macOS compiler probe is CI verified for synthetic shader tests, DXIL mapping, source export, and generation of the selected `ldexp` fixture's 2,748-byte DXIL container. The new app integration generates DXIL from the bundled GFX10 input at runtime when the diagnostic is invoked. On-device execution of the linked compiler is verified for the synthetic fixture. The opt-in device build now adds the converter and a translated GPU diagnostic for the same fixture. CI and device results for the new path are pending. Persistent internal caching follows successful readback. See [`docs/RDNA2_COMPILER_PROBE.md`](docs/RDNA2_COMPILER_PROBE.md) and [`SSDProbe/README.md`](SSDProbe/README.md#shader-lab-v01).

## Build and storage constraints

The app can also be built locally on macOS with Xcode and XcodeGen; see [`docs/BUILDING_ON_MACOS.md`](docs/BUILDING_ON_MACOS.md). The primary build path is GitHub Actions on a hosted macOS runner, so the project does not require the developer to own a Mac. CI should validate compiler builds and synthetic DXIL fixtures, but production shader conversion and writes to the iPhone's internal app cache are intended to happen on the target device. CI success proves compilation and packaging, not installation or device compatibility. Signing requires an appropriate signing path and provisioning profile.

The current external-SSD path must use iOS document-picker access and security-scoped URLs, handle drive removal and lost access, and read data in place without silently copying the full title into app storage. A source folder on iPhone internal storage may be supported later through a separately designed file-access path. Throughput and power stability must be measured on the actual iPhone and SSD.

Keep title data, keys, and generated game assets out of the repository and CI artifacts. Review each reference project's license and third-party notices before reusing code.

## Milestones

1. Build SSD Probe on the macOS runner and install it through the chosen sideloading path.
2. Verify SSD folder selection, sustained reads, disconnect behavior, and recovery on the iPhone.
3. Run the mixed CPU and Metal memory test in stages; record memory footprint, headroom, throughput, compute failures, and temperature. Set a lower target if the system becomes unstable.
4. Prove the signed iOS execution path for a small, game-independent AOT-generated ARM64 module; do not assume macOS AOT behavior transfers to iOS.
5. CI-export the selected synthetic `ldexp` GFX10 fixture and compiler-generated DXIL, verify hashes and manifest against the pinned source, then adapt app dispatch to its root-constant/output-descriptor ABI. Audit transitive dependency licenses under GPL-3.0-only before source reuse.
6. Prove a standalone host and iOS ARM64 build of the shader crate.
7. Link the supported Apple converter API into the iPhone app and implement the translated shader's actual resource ABI.
8. Convert the exact DXIL on-device; record compiler/converter versions, stage evidence, and artifact hashes, then persist and reload the library from the target iPhone's internal app cache.
9. Run Shader Lab on iPhone and require translated library load, correct dispatch output, persistent internal-cache write, and a later cache hit before claiming translation success on the tested iPhone 17. Broader support requires validation on each intended newer iPhone generation.
10. Reassess feasibility before expanding toward a full compatibility layer.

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
