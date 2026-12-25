# MetalCity Project Summary

## Goal

MetalCity is a research project investigating whether an Xbox Series X|S title could run locally on an iPhone 17 through an iOS compatibility layer. Large title files are intended to remain on an external SSD and be read in place. The IPA should contain the launcher and essential runtime components, not a full copy of the title.

This is a long-term feasibility goal. MetalCity does not currently run Xbox games or GTA VI.

## Relevant projects

Research checked on 2026-12-25. These projects serve different roles; none is a ready-made iPhone runtime.

### Metal and Apple-platform direction

[MetalVI](https://github.com/Aoody743/MetalVI) is the closest graphics architecture reference. It is developing an Xbox D3D12.X and RDNA2 shader path that renders through its own Metal backend and uses unified memory. Its current host still depends on Wine and Rosetta 2 on macOS. Its own roadmap places iPad and iPhone after a native host and an ARM64 game-code path. Study its Metal backend, shader translation, memory handling, and test fixtures; do not treat it as an iOS port that can be dropped into MetalCity.

### Xbox Series runtime references

[larp-more-better](https://github.com/larp-more-better/larp-more-better) is a general-purpose Windows x64 Xbox Series GDK compatibility and translation runtime. Its loader, console-library implementations, D3D12 translation, shader compiler, and cache are useful technical references. It does not target iOS. Its repository is GPL-3.0; review the license and third-party notices before reusing code.

[XCL](https://github.com/xcl-dev/xcl) is an independent Xbox Series GDK-to-Windows compatibility layer. Its system-library and RDNA2 shader translation work provides a useful comparison with LARP and MetalVI. It is Windows-only and does not provide an iOS CPU or Metal path. Check its current repository license before considering code reuse.

### Launcher reference

[Americas Launcher](https://github.com/isaac-btw/AmericasLauncher) is the strongest GTA VI desktop-launcher reference found for runner setup: it installs, updates, builds, and launches multiple Xbox Series compatibility runners and exposes runner-specific settings and logs. The primary project targets Windows; its README points to separate community Linux and macOS versions. It is a frontend, not a translation layer, and none of these desktop paths provides an iPhone runtime. Use it to inform a future MetalCity launcher’s runner setup and diagnostics, not as a runtime dependency.

## Technical shape and main blockers

The intended path would have to provide all of the following:

1. Read title data from a user-selected, security-scoped external SSD folder without copying the full title into app storage.
2. Execute Xbox x86-64 code on iPhone ARM64. iOS does not provide Rosetta 2, so the desktop projects' CPU execution paths do not transfer directly.
3. Implement the required Xbox system libraries and storage, input, audio, and synchronization behavior.
4. Translate D3D12.X calls and RDNA2 shaders to iOS Metal, including resource layout, synchronization, and residency.
5. Keep memory use, sustained GPU load, and thermals within iPhone and iOS process limits.

The CPU/runtime path and the D3D12.X-to-Metal path are separate major projects. A launcher or generic Vulkan-to-Metal layer alone does not solve either one. Prioritize direct Metal research; add an intermediate graphics layer only if a concrete component needs it.

## Current prototype: SSD Probe

[SSD Probe](SSDProbe/README.md) is the current device-testing milestone. It selects a folder through the iOS Files picker, reads the largest non-empty file directly from the selected location, and reports sequential and scattered-read performance.

It also has a 30-second SSD test and a five-minute mixed CPU and Metal memory test. The mixed test targets up to 5 GiB across an SSD-read CPU cache and staged shared Metal buffers, with a small compute shader running on one buffer. Diagnostics include compute pass count and time, sampled minimum headroom, and current and peak iOS thermal state. The target uses app-limit headroom at test start with a 128 MiB planning margin above the 1 GiB reserve. It stops after two consecutive one-second samples below 1 GiB and checks the reserve again at completion. LiveContainer reports host-process memory, and termination can still happen between samples. This synthetic test measures storage and memory behavior; it does not emulate game assets, Xbox APIs, or a console renderer. The diagnostic changes need a successful GitHub build and device run before they are considered verified.

## Build and storage constraints

There is no Mac in the project setup. GitHub Actions uses a macOS runner, XcodeGen, and Xcode to build and package an unsigned IPA. CI success proves compilation and packaging, not installation or device compatibility. Signing requires an appropriate signing path and provisioning profile.

The app must use iOS document-picker access and security-scoped URLs for the external SSD. It must handle drive removal and lost access without silently copying the full title to internal storage. Throughput and power stability must be measured on the actual iPhone and SSD.

Keep title data, keys, and generated game assets out of the repository and CI artifacts. Review each reference project's license and third-party notices before reusing code.

## Milestones

1. Build SSD Probe on the macOS runner and install it through the chosen sideloading path.
2. Verify SSD folder selection, sustained reads, disconnect behavior, and recovery on the iPhone.
3. Run the mixed CPU and Metal memory test in stages; record memory footprint, headroom, throughput, compute failures, and temperature. Set a lower target if the system becomes unstable.
4. Prototype small, game-independent x86-64-to-ARM64 and Xbox API workloads before attempting any full-title execution.
5. Prototype and validate shader and resource translation separately with synthetic inputs.
6. Reassess feasibility before expanding toward a full compatibility layer.

## Project links

- [MetalVI repository and architecture](https://github.com/Aoody743/MetalVI)
- [larp-more-better repository and license](https://github.com/larp-more-better/larp-more-better)
- [XCL repository](https://github.com/xcl-dev/xcl)
- [Americas Launcher repository and license](https://github.com/isaac-btw/AmericasLauncher)
- [Apple: Providing access to directories](https://developer.apple.com/documentation/uikit/providing-access-to-directories)
- [Apple: External storage devices on iPhone](https://support.apple.com/en-euro/guide/iphone/iph95baac91f/ios)
- [GitHub-hosted macOS runners](https://docs.github.com/en/actions/using-github-hosted-runners/about-github-hosted-runners)
