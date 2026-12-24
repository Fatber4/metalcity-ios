# Project Summary: GTA VI on iPhone 17

## Goal

Explore whether a legitimate Xbox Series X|S copy of *Grand Theft Auto VI* can be made to run locally on an iPhone 17, using a native iOS compatibility layer inspired by projects such as VODKA, Larp, and MetalVI. Large game files must remain on an external SSD and be read from there during use; the IPA should contain only the launcher and essential runtime files. Since the team does not have a Mac, use GitHub-hosted macOS runners for Apple-platform builds and automation.

This is a research and feasibility project. Native, playable GTA VI on an iPhone is an ambitious long-term target, not something existing projects establish as currently achievable.

## What the reference projects suggest

- **VODKA** is an Xbox Series compatibility layer for Windows x64. Its approach provides useful reference points for loading a user-supplied title and translating console graphics and system interfaces, but it does not directly provide an iOS runtime.
- **MetalVI** is explicitly aimed at running Xbox Series titles on Mac, translating D3D12.X graphics work to Metal. Its architecture and shader translation work may inform a future Apple GPU backend, but macOS support does not imply an iOS port.
- **Larp** is a project to study for reusable concepts and implementation details. Confirm its current scope, license, maturity, and platform assumptions before basing dependencies or milestones on it.

The Xbox Series environment is based on x86-64, while iPhone 17 uses Apple silicon (ARM64). A practical design would need to address CPU instruction translation, Xbox system APIs, D3D12.X graphics and shader translation to Metal, storage and package loading, input, audio, memory limits, and thermal behavior. A graphics translation layer alone would not be enough.

## Build strategy without a Mac

GitHub-hosted macOS runners can provide a remote Apple build environment for CI, compilation, and packaging. They do not replace a physical iPhone for device testing, and signing or installation still needs an appropriate Apple development and provisioning setup. Plan for a minimal iOS app shell and CI pipeline first, then add translation components incrementally. Keep signing credentials in protected CI secrets and avoid committing them to the repository.

## External SSD storage requirement

The launcher and essential runtime belong in the IPA. The large title data stays on the external SSD and is read in place; copying the game to internal iPhone storage is outside the design. The user selects the title folder through iOS Files/document picker access, and the app must use the granted security-scoped access while reading. It should detect a missing or disconnected drive, stop safely, and resume only after the user reconnects and reselects or restores access. Do not assume a stored raw path remains valid.

This keeps bulk game data off the phone, but it does not eliminate iPhone storage needs for the app, saves, logs, or any explicitly designed small temporary data. The prototype must verify that the chosen title layout can be accessed through iOS file APIs and that direct reads from the SSD sustain the access pattern required by the runtime. Avoid silently falling back to copying the full title internally. Apple supports external drives through Files, with supported formats and hardware/power requirements; the app still needs user-granted document access to files outside its own container.

## Main feasibility risks

1. **Runtime scope:** GTA VI is a modern, demanding Xbox Series title. A broad compatibility layer would be a major reverse-engineering and systems project; compatibility for one game would still require substantial work.
2. **CPU execution:** Xbox x86-64 code must run on ARM64. Dynamic translation can be central to performance, but the available iOS execution and signing model must be validated for the intended distribution path and current iOS version.
3. **Graphics and memory:** D3D12.X behavior, shader formats, GPU synchronization, resource residency, and Metal feature coverage all need careful handling. iPhone memory and sustained thermal limits may prevent useful performance even if startup is achieved.
4. **Build versus runtime:** A successful GitHub build only proves the code compiled. It does not show that the app can be installed, launch the title, render correctly, or sustain playable performance on the phone.
5. **Legal and access boundaries:** Work only with game files and keys the user is authorized to use. Do not distribute Rockstar or Microsoft game assets, keys, or proprietary code. Review the licenses of reference projects before copying or linking their code.

## Suggested milestones

1. **Reconnaissance:** Document the iPhone 17 model and iOS version, inspect the available legitimate title files and their formats without redistributing them, and map each reference project's license, supported host, and current capabilities.
2. **CI proof:** Establish a minimal iOS/Metal project that builds on a GitHub-hosted macOS runner. Separate compilation artifacts from device-tested results.
3. **Direct SSD proof:** From the iPhone, select a test folder on the external SSD and read/validate files in place without copying them into the app container. Test disconnect/reconnect behavior and sustained read throughput.
4. **Device proof:** Install and run a minimal Metal test app on the iPhone, recording device model, iOS version, build identity, and sustained GPU behavior.
5. **Translation research:** Prototype isolated, legally reviewable components (for example, file-format inspection or a small shader translation experiment) before attempting a full game boot.
6. **Vertical slice:** Define a narrow success criterion, such as loading a test workload directly from the SSD and presenting frames, then measure correctness, frame time, memory, storage throughput, and temperature.
7. **Go/no-go review:** Reassess feasibility before expanding toward GTA VI. Treat a full game launch and sustained play as separate milestones.

## Early success criteria

- Reproducible iOS build from GitHub Actions.
- Install and launch the project on the target iPhone.
- Select and read the test title folder directly from an external SSD without copying large files into internal storage.
- A documented, legally sourced test workload runs through one validated translation path.
- Measured and repeatable rendering, frame pacing, memory use, and thermal behavior.
- A documented compatibility and licensing plan before testing commercial game content.

## Initial assessment

GitHub runners solve the missing-Mac build problem well enough to begin. They do not solve the much larger runtime, performance, signing, or on-device debugging challenges. Direct external SSD access is a core product constraint and needs an early iPhone proof: iOS can expose external-drive files through Files and user-authorized document access, but app access must handle security-scoped URLs and drive removal, and read performance must be measured on the actual device. The strongest first target is a reproducible iOS Metal build and a direct-SSD read smoke test, followed by small translation experiments. A claim that GTA VI is running should wait until the game itself has been launched on the iPhone and sustained performance has been measured.

## References

- [VODKA compatibility layer guide](https://vodkawindows.com/en/guides/xbox-series-compatibility-layer/)
- [MetalVI architecture](https://github.com/Aoody743/MetalVI/blob/main/docs/architecture.md)
- [Apple App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/)
- [Apple: Connect external storage devices to iPhone](https://support.apple.com/en-euro/guide/iphone/iph95baac91f/ios)
- [Apple: Providing access to directories](https://developer.apple.com/documentation/uikit/providing-access-to-directories)
- [Apple: Security-scoped URLs](https://developer.apple.com/documentation/Foundation/NSURL)
- [GitHub-hosted runners documentation](https://docs.github.com/en/actions/using-github-hosted-runners/about-github-hosted-runners)
