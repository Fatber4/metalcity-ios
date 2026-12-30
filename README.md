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
| Local real-title inventory | Synthetic analyzer CI passed for import resolution and forwarders |
| Bounded real-title CPU AOT | One local DLL lifted and linked as unsigned ARM64 on Windows. Device execution remains unverified |
| Upstream runtime diagnostic | Synthetic RT_MULTI execution verified on iPhone |
| Controlled title DLL inspection | iPhone 17 verified image registration, relocation, import inspection and function mapping for one locally prepared DLL |
| Typed title imports | iPhone 17 verified 63/63 bindings and 11/11 synthetic exception cases on 0.4.22 |
| Controlled real DLL initialization | iPhone 17 verified attach and detach for VCRuntime140, VCRuntime140_1, and the FidelityFX loader in the 0.4.27 shared process |
| Shared guarded process preflight | iPhone 17 verified 8/8 registered images, 598,282 executable relocations, 659/1,186 bindings, the Win32 and CRT SSD probe, and cleanup on 0.4.28 |
| Private CRT scratch files | The 0.4.29 Windows diagnostic verifies binary writes to session-owned scratch storage alongside read-only SSD access |
| Checked runtime services | The 0.4.30 Windows diagnostic verifies bounded CRT formatting, a guest-callable root-signature blob, XMem region queries and the rebased allocator hook table |
| Shared synchronization and CRT | The 0.4.31 Windows runtime adds bounded exclusive synchronization, secure tokenization and integer conversion. XboxBvhBuilder binds 57/57 imports and waits on MSVCP140 initialization |
| Supervised workers and expanded CRT | The 0.4.32 Windows diagnostic runs lifted synthetic workers and adds checked C-locale conversions and math. Commercial thread creation and the remaining DLL lifecycles are gated |
| Worker teardown and module lifetime | The 0.4.33 Windows diagnostic verifies lifted thread handle calls, TLS and DLL notification order, FLS destruction, and image pins through worker join |
| Shared events and CRT services | The 0.4.34 Windows tests cover unnamed events, standard streams, C-locale state, and lifted quick-exit callback ordering and interrupted cleanup. The guarded Windows diagnostic exercised Bink’s real attach and detach. |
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

The local analyzer traces imports from the entry module and can select a small dependency for bounded AOT. The iPhone 17 verified all 63 imports for the prepared pair. The Windows lifted runtime passed the checked guest memory and rollback fixture and initialized both DLLs in dependency order. A private paired IPA exposes the same attempt from Diagnostics. [Local compatibility guide](docs/REAL_TITLE_COMPATIBILITY.md) · [Controlled initialization test](docs/CONTROLLED_DLL_INITIALIZATION.md)

The Windows batch builder prepares private PE modules against one ARM64 runtime and can resume optimized compilation from validated generated C. The guarded process preflight maps the original executable supplied from the SSD, applies relocations, sets up the first guest thread and verifies live import bindings. It probes Win32 reads and binary CRT streams separately from guest file calls made during attach. The executable entry still requires additional checked code, imports and dependency initialization. [Full-title AOT preparation](docs/FULL_TITLE_AOT.md#shared-crt-and-process-services-0428)

Contributions with synthetic fixtures and reproducible tests are welcome. Use lawfully obtained software for local research and keep proprietary game files, keys, SDK materials, game-derived binaries and signing credentials local. [Roadmap](docs/ROADMAP.md) · [Research summary](PROJECT_SUMMARY.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

MetalCity iOS is an independent project with no affiliation with or endorsement from Apple, Microsoft, or game publishers. Project source uses GPL-3.0-only. See the [license](LICENSE) and [third-party credits](THIRD_PARTY_NOTICES.md).
