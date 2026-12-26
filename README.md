# MetalCity iOS

MetalCity iOS source is licensed under GPL-3.0-only; see [`LICENSE`](LICENSE) and preserve third-party notices.

The synthetic system API bridge passed on the base iPhone 17 with checksum 394, ten imports and zero live allocations or handles. The guest SSD diagnostic now uses a Windows-recompiled PE to request bounded reads from a test file selected on the external SSD. The iPhone 17 passed the large-file streaming, cancellation, disconnect cleanup and reconnect recovery tests. [System API bridge](docs/XBOX_SYSTEM_API_BRIDGE.md) · [Guest SSD test instructions](docs/GUEST_FILE_IO.md)

MetalCity iOS aims to become a reusable Xbox Series X|S compatibility runtime. It initially targets newer iPhones with at least 8 GB of physical RAM. The base iPhone 17 is the primary development and testing device. Future development may extend support to additional iPhones and Apple Silicon Macs through a shared Metal-based runtime.

iOS determines available process memory dynamically. The base iPhone 17 showed approximately 6 GB of process headroom under tested conditions. Runtime budgets should adapt to measured headroom and Metal capabilities, allowing larger caches, texture residency and streaming budgets where appropriate. Platform compatibility requires device and OS testing.

The planned distribution pairs a generic IPA with local Windows AOT compilation and game-specific IPA packaging. Original assets stay on external SSD. The iPhone translates shaders and stores reusable Metal libraries internally. The project roadmap records the verified Windows ABI milestones and remaining platform work. [Project summary](PROJECT_SUMMARY.md)

The current storage goal is to read large game data directly from an external SSD. Support for game files already stored on iPhone internal storage may be considered later; it is outside the current milestone. The IPA should contain the launcher and essential runtime files, not a copy of the full game. You can build the project locally on a Mac with Xcode, or use GitHub-hosted macOS runners. Runner-based builds are the primary supported workflow, so owning a Mac is not required.

## Launcher and diagnostics

Game Library can launch the prepared large-asset fixture with quick and sustained profiles. The Windows lifted guest passed boundary reads across 4 GiB and failure cleanup. On iPhone 17, the quick and sustained tests passed, including reads beyond 4 GiB. Cancellation released resources, and a quick retry passed after a user-confirmed SSD disconnect. [Build and test prepared streaming](docs/PREPARED_GAME_STREAMING.md)

The prepared synthetic package can be associated with an external fixture folder in Game Library. Its **Launch Test** action runs the BareMetalVI-recompiled Guest SSD fixture and reports the result. The base iPhone 17 on iOS 27.3 passed the prepared synthetic launch twice through SideStore. Saved folder access required reauthorization once. This test uses a 12,296-byte fixture and does not launch a full game. [Preparation and device test](docs/PREPARED_GAME_RUNTIME.md)

MetalCity iOS opens to Home with links to Game Library and Diagnostics. Shader Lab is available under Diagnostics. The library remembers selected asset folders and shows preparation requirements. Open **Diagnostics ? SSD Probe** for storage and memory tests, or **Diagnostics ? CPU and System APIs** for the AOT and system probes. [Launcher guide](docs/LAUNCHER.md)

[SSD Probe](SSDProbe/README.md) measures in-place external SSD reads and mixed CPU and Metal workloads. On the base iPhone 17, the Windows-built ARM64 control passed 5/5 and the first BareMetalVI-recompiled x86-64 fixture passed 6/6. The second signed iPhone fixture passed 8/8 with PE DIR64 relocations, bounded indirect calls and a typed import. Windows also validated the second fixture against 24 native x86-64 executions. [Windows-to-iOS toolchain](docs/WINDOWS_AOT_TOOLCHAIN.md) · [BareMetalVI AOT runtime](docs/BAREMETALVI_AOT.md)

The ABI v3 fixture recompiles `game.exe` and `engine.dll` separately and resolves a named import between them. Windows passed eight native comparisons and the signed iPhone 17 diagnostic passed 10/10 on iOS 27.3. [Cross-module build and test](docs/BAREMETALVI_AOT.md#abi-v3-cross-module-fixture)

The probe is a storage and memory experiment. Its current hardware results are from the iPhone 17 reference test device; they do not establish compatibility across later iPhone models or prove that a console game, its assets, or its shaders can run on iPhone. See [Project Summary](PROJECT_SUMMARY.md) for the current project shortlist, goals, constraints, and feasibility risks.

Shader Lab compiled the bundled GFX10 fixture to DXIL and Metal on the base iPhone 17 and verified all 1,536 outputs across three iterations. A separate fresh-process cache test loaded the saved library with zero compiler and converter calls and validated all 512 GPU values again. [Shader cache procedure and results](docs/APPLE_METAL_CONVERTER.md#persistent-library-cache)

## Build

For a local Mac build, follow the [macOS build tutorial](docs/BUILDING_ON_MACOS.md). The [SSD Probe workflow](.github/workflows/ssd-probe.yml) is the primary build path: it uses XcodeGen and Xcode on a GitHub-hosted macOS runner and uploads an unsigned IPA artifact. For a generic install requesting increased memory, use `MetalCity-memory-sideload.ipa` with a signer that supports the entitlement. For Windows repacking, start with the unsigned generic IPA. [Signing and memory verification](docs/IOS_MEMORY_SIGNING.md)

The [Shader Subsystem CI workflow](.github/workflows/shader-subsystem.yml) builds the pinned compiler for device and Apple Silicon simulator, runs the linked GFX10 diagnostic and container/cache unit tests on the simulator, and packages an unsigned ARM64 iOS app. The [December 25 CI run](https://github.com/Fatber4/metalcity-ios/actions/runs/51789047305) built both static libraries and the ARM64 IPA and passed all 14 simulator tests.

The [RDNA2 Compiler Probe](.github/workflows/rdna2-compiler-probe.yml) checks out the pinned BareMetalVI compiler on macOS, runs its synthetic shader tests, validates compiler-emitted DXIL, exports pinned GPU test sources, and builds the isolated shader crate for iOS ARM64. The earlier host suite passed 670 tests (3 ignored), emitted 31 structurally valid DXIL containers, and mapped them to 20 Wave32 tests. The synthetic `ldexp` fixture exporter emitted a 2,748-byte DXIL container, and the pinned crate built for `aarch64-apple-ios`. The [linked compiler diagnostic](docs/RDNA2_DEVICE_COMPILER.md) has since passed in CI and on iPhone 17 for this input. See the [probe results](docs/RDNA2_COMPILER_PROBE.md) and [linked compiler audit](docs/RDNA2_DEVICE_COMPILER.md).


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](docs/GUEST_LARGE_FILE_STREAMING.md)


The iPhone 17 passed the synthetic fixture for three named Win32 Kernel32 timing APIs. Actual Xbox title import compatibility remains pending. [Named system library imports](docs/XBOX_SYSTEM_LIBRARIES.md)
