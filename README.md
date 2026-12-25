# MetalCity iOS

MetalCity iOS source is licensed under GPL-3.0-only; see [`LICENSE`](LICENSE) and preserve third-party notices.

MetalCity iOS is a research project exploring whether Xbox Series X|S software could run locally on newer iPhone models through an iOS compatibility layer. iPhone 17 is the current reference test device, not the only target. Its SSD Probe prototype tests external-drive access, sustained reads, memory pressure, and a small Metal workload. It does not run Xbox games.

The current storage goal is to read large game data directly from an external SSD. Support for game files already stored on iPhone internal storage may be considered later; it is outside the current milestone. The IPA should contain the launcher and essential runtime files, not a copy of the full game. You can build the project locally on a Mac with Xcode, or use GitHub-hosted macOS runners. Runner-based builds are the primary supported workflow, so owning a Mac is not required.

## Current prototype

[SSD Probe](SSDProbe/README.md) is the active milestone. It lets the user select an SSD folder through Files, reads the largest file directly from that folder, measures sequential and scattered reads, and offers a quick SSD stream test or a five-minute mixed CPU and Metal memory test.

The probe is a storage and memory experiment. Its current hardware results are from the iPhone 17 reference test device; they do not establish compatibility across later iPhone models or prove that a console game, its assets, or its shaders can run on iPhone. See [Project Summary](PROJECT_SUMMARY.md) for the current project shortlist, goals, constraints, and feasibility risks.

The target shader path compiles GFX10 to DXIL and converts DXIL to a Metal library on the target iPhone, then stores that library in the iPhone's internal app cache. Game files remain on the external SSD in the current storage design. CI builds the compiler and validates synthetic inputs; it is not the production shader-compilation location. The new Shader Lab diagnostic calls the linked Rust compiler on a bundled synthetic GFX10 input and checks the resulting DXIL container. On the iPhone 17 reference device, the diagnostic compiled the 28-byte input in 2.52 ms and produced 2,748 bytes of DXIL matching the host reference SHA-256. An opt-in device build adds on-device Metal conversion and translated GPU readback for the same fixture. That build and device execution await verification. Persistent cache reuse follows GPU readback. The native Metal control is never counted as a translation pass. See [Shader Lab status](SSDProbe/README.md#shader-lab-v01), the [translator research](docs/RDNA2_TRANSLATOR_RESEARCH.md), and [Apple converter notes](docs/APPLE_METAL_CONVERTER.md).

## Build

For a local Mac build, follow the [macOS build tutorial](docs/BUILDING_ON_MACOS.md). The [SSD Probe workflow](.github/workflows/ssd-probe.yml) is the primary build path: it uses XcodeGen and Xcode on a GitHub-hosted macOS runner and uploads an unsigned IPA artifact. The artifact needs a signing and installation path before device use; a successful CI build confirms compilation only.

The [Shader Subsystem CI workflow](.github/workflows/shader-subsystem.yml) builds the pinned compiler for device and Apple Silicon simulator, runs the linked GFX10 diagnostic and container/cache unit tests on the simulator, and packages an unsigned ARM64 iOS app. The [December 25 CI run](https://github.com/Fatber4/metalcity-ios/actions/runs/51789047305) built both static libraries and the ARM64 IPA and passed all 14 simulator tests.

The [RDNA2 Compiler Probe](.github/workflows/rdna2-compiler-probe.yml) checks out the pinned BareMetalVI compiler on macOS, runs its synthetic shader tests, validates compiler-emitted DXIL, exports pinned GPU test sources, and builds the isolated shader crate for iOS ARM64. The earlier host suite passed 670 tests (3 ignored), emitted 31 structurally valid DXIL containers, and mapped them to 20 Wave32 tests. The synthetic `ldexp` fixture exporter emitted a 2,748-byte DXIL container, and the pinned crate built for `aarch64-apple-ios`. The [linked compiler diagnostic](docs/RDNA2_DEVICE_COMPILER.md) has since passed in CI and on iPhone 17 for this input. See the [probe results](docs/RDNA2_COMPILER_PROBE.md) and [linked compiler audit](docs/RDNA2_DEVICE_COMPILER.md).
