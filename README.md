# MetalCity iOS

MetalCity iOS is an experimental Xbox Series X|S compatibility runtime for iPhone. The current build runs synthetic diagnostics. Commercial Xbox game startup and playability remain unverified.

## Feature status

| Feature | Status |
| --- | --- |
| Launcher and Game Library | Device verified with prepared synthetic packages |
| Windows-to-iOS ARM64 toolchain | Windows build, local IPA packaging and device loading verified |
| x86-64 AOT execution | Device verified with synthetic guests |
| Cross-module imports and relocations | Device verified for the synthetic ABI v3 fixture |
| System API bridge | Device verified with synthetic calls |
| Named Win32 clock imports | Device verified for three Kernel32 timing APIs |
| RDNA2-to-Metal translation | Device verified for the synthetic compute shader |
| Persistent shader cache | Device verified across app launches for that fixture |
| External SSD guest I/O | Device verified with deterministic fixtures |
| Reads beyond 4 GiB | Device verified through the prepared launcher |
| Cancellation and reconnect recovery | Device verified with manual recovery. Automatic bookmark recovery remains unverified |
| Prepared synthetic game launch | Device verified |
| Local real-title inventory | Implemented and tested locally on the analyzer feature branch. Synthetic CI remains pending |
| Commercial title startup | Unverified |
| Full D3D12.X rendering | Research |
| Xbox One and Apple Silicon macOS support | Future research |

## Target devices

The initial target is newer iPhones with at least 8 GB of physical RAM. The base iPhone 17 is the primary development and test device. Physical RAM and available process headroom are separate. See the [compatibility record](docs/IOS_COMPATIBILITY.md) and [iOS memory signing guide](docs/IOS_MEMORY_SIGNING.md).

## How it works

Windows recompiles x86-64 code ahead of time and prepares game-specific IPAs locally. On iPhone, the launcher loads signed ARM64 modules without JIT. Original assets stay on an authorized external SSD. The shader pipeline translates RDNA2 to DXIL and converts it to Metal on-device, then caches reusable Metal libraries internally. GitHub Actions builds generic app artifacts and tests synthetic fixtures. [Architecture](docs/ARCHITECTURE.md)

## Build and try it

1. Build on a Mac with Xcode or use a GitHub-hosted macOS runner. [Build and installation guide](docs/BUILDING.md)
2. Sign and install the app. Use the unsigned generic artifact when adding local modules, and select the memory-request IPA for a generic sideload test with an eligible signer.
3. Open **Diagnostics** for SSD Probe, CPU and System APIs, or Shader Lab. To try the prepared launch path, use an external SSD that iOS can mount and that supports files above 4 GiB for the large fixture. [Launcher guide](docs/LAUNCHER.md) · [Prepared streaming guide](docs/PREPARED_GAME_STREAMING.md)

## Roadmap and contributions

The analyzer feature branch now includes static loader preflight for named and ordinal exports and local forwarders. Xbox system bindings and executable startup remain unverified. [Loader report guide](docs/REAL_TITLE_COMPATIBILITY.md)

The next research milestone is entry-point dependency tracing, API-set resolution and prioritizing loader gaps. See the [roadmap](docs/ROADMAP.md) and [research summary](PROJECT_SUMMARY.md). Contributions with synthetic fixtures and reproducible tests are welcome. Use lawfully obtained software for local research and keep proprietary game files, keys, SDK materials, game-derived binaries and signing credentials local. [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

MetalCity iOS is an independent project with no affiliation with or endorsement from Apple, Microsoft, or game publishers. Project source uses GPL-3.0-only. See the [license](LICENSE) and [third-party credits](THIRD_PARTY_NOTICES.md).
