# Windows-to-iOS ARM64 toolchain proof

The [full-title Windows batch guide](FULL_TITLE_AOT.md) covers resumable compilation from cached generated C, memory-aware compiler scheduling, isolated lift repairs and local packaging around one shared runtime.

The controlled title diagnostic uses the same local framework packager and a generic unsigned IPA from the matching device build. The packager checks the unsigned framework digest and requires the ABI 2 entry point marker in the app. [Private Windows packaging and SideStore acceptance](REAL_TITLE_COMPATIBILITY.md#typed-import-verification)

The expanded system provider framework retains the ABI 2 entry point, so an existing ABI 2 generic IPA can run the binding check. Use a generic IPA built from the system imports branch to test the updated app's diagnostics and build version.

For prepared large-asset streaming, combine the existing `-LargeStreamFixture` build and `package --large` with the synthetic AppX metadata. The packager writes a schema 3 manifest and embeds the ARM64 module. [Windows commands and device acceptance](PREPARED_GAME_STREAMING.md)

The generic IPA opens the launcher and diagnostics. For the Game Library launch test, use the [prepared synthetic runtime guide](PREPARED_GAME_RUNTIME.md), which embeds the short Guest SSD fixture and schema 2 runtime manifest. The standalone C diagnostic route below uses schema 1.

## Show game metadata on Home

Use the generic IPA from a build containing the metadata display and the synthetic dylib from the Windows build instructions below. Pass `-GameFolder` when repacking. For a test with no game files, use the included synthetic manifest.

```powershell
.\tools\windows\package-test-ipa.ps1 -GenericIpa .\build\windows-ios\MetalCity-generic-unsigned.ipa -Library .\build\windows-ios\metalcity_test.dylib -OutputIpa .\build\windows-ios\MetalCity-synthetic-game-unsigned.ipa -GameFolder .\tools\windows\fixtures\synthetic-xbox-game
```

Sign the output and install it. Home should show **MetalCity Synthetic Xbox Game**, version **1.2.3.4**, and **Xbox Series X|S**. Game launch remains unavailable.

The packager also writes a versioned preparation record with the diagnostic framework name and its unsigned SHA-256. Home checks the record and the presence of the supported diagnostic framework. Signing can change the framework hash, so the recorded digest identifies the pre-signing build. This check establishes module presence only. Executable validation, game ABI checks and launch remain future work.

The packager looks for `AppXManifest.xml` at the supplied folder root, ignoring filename case. It reads `Properties/DisplayName` or a literal application visual display name and `Identity/@Version`. It stores only the display name, version and platform in the IPA. This option is scoped to Xbox Series packages supplied by the user. It assigns the platform label because the manifest's device family can say `Windows.Universal`. Resource-only names such as `ms-resource:Name` require separate resolution.

Microsoft documents `AppXManifest.xml` as generated package metadata. A loose game folder may come from a different stage of the build pipeline. [Microsoft GDK manifest overview](https://learn.microsoft.com/en-us/gaming/gdk/docs/features/common/game-config/microsoftgameconfig-overview)

On launcher builds, open **Diagnostics → CPU and System APIs** for the CPU Toolchain tests. The generic IPA and local packaging paths are unchanged. [Launcher guide](LAUNCHER.md)

The guest SSD milestone uses the shared Windows build script with `-GuestSSDFixture` and embeds its ARM64 framework in the matching generic IPA. The package check requires the guest SSD diagnostic in the app binary. [Guest SSD Windows commands and SideStore steps](GUEST_FILE_IO.md#build-on-windows-and-test-on-iphone)

## Status

**IMPLEMENTED** — Windows scripts build a synthetic C dylib and embed it in an unsigned MetalCity IPA. The iOS diagnostic opens the fixed framework path in its own app bundle and calls the exported C function without JIT.

**WINDOWS VERIFIED** — Windows x64 PowerShell 5.1 and LLVM 21.1.8 produced a 32,896-byte thin ARM64 Mach-O dylib. The structural checker and LLVM both confirmed the iPhoneOS target, iOS 17.0 deployment, framework install name and export. The Windows packager verified the resulting archive against an earlier unsigned Shader Subsystem CI IPA. That older app predates the CPU Toolchain diagnostic.

**LOCALLY VALIDATED** — The Python suite checks archive safety, metadata, export validation, replacement, input preservation and cleanup after output-validation failure. The default synthetic link interface was used for the real Windows build. The optional Apple SDK path still needs a build with an authorized iPhoneOS SDK.

**CI VERIFIED** — Commit `8164af1` passed 10 toolchain tests, four Rust bridge tests, and 20 simulator tests. CI built and uploaded `MetalCity-generic-unsigned.ipa`. The downloaded generic IPA matched the local packaging input, and the unsigned framework executable matched the Windows-built dylib byte for byte. Commit `89778d1` previously passed 19 simulator tests and built the converter-enabled IPA. [Windows toolchain CI run](https://github.com/Fatber4/metalcity-ios/actions/runs/51827713988)

**DEVICE VERIFIED (previous milestone)** — The base iPhone 17/A19 on iOS 27.3 under LiveContainer installed via SideStore passed both shader-cache runs. Cold PID 18817 wrote a 5,340-byte library in a 30.89 ms total run, with one compiler and one converter invocation. Warm PID 18837 loaded a library with the same SHA-256 in a 19.09 ms total run, with zero invocations of either stage. Both runs matched all 512 GPU values and preserved all guards.

**DEVICE VERIFIED** — The user installed the locally packaged IPA directly through SideStore and launched MetalCity from its own Home Screen icon on a base iPhone 17 running iOS 27.3 (24C69). MetalCity loaded the signed framework, resolved `metalcity_test_add`, and matched all five expected results. The bundled ARM64 C probe and native Metal compute check also passed. The native library test took 21.160 ms overall, with 25 MB footprint and 3.27 GB process headroom before and after the test. This result closes the synthetic Windows-to-iOS toolchain milestone. The initial target remains newer iPhones with at least 8 GB physical RAM. Apple Silicon Mac support is future research.

## Windows requirements

- Windows PowerShell 5.1 or PowerShell 7 and Python 3.11 or newer. The packaging and validation tools only need the Python standard library.
- Install the official Windows LLVM 21.1.8 build. The checker accepts Clang and Mach-O LLD 19 or newer and executes a real compile, link and inspection to catch compatibility problems. Put `clang.exe`, `ld64.lld.exe` and `llvm-objdump.exe` on PATH or point `-LlvmBin` or `METALCITY_LLVM_BIN` at their directory. Use LLVM builds with the AArch64 target and Mach-O linker enabled. [LLVM 21.1.8 release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-21.1.8) · [LLD documentation](https://lld.llvm.org/)
- The dependency-minimal fixture uses no Apple headers or imported functions. Its project-authored text-based link interface names the system `/usr/lib/libSystem.B.dylib` install name. iOS supplies that dependency. The interface contains no Apple SDK files or implementation. The manifest records `sdkSource: synthetic-interface` and a null `appleSDKVersion` for this path.
- For a real SDK link, supply `-SdkRoot` or `METALCITY_IOS_SDK` pointing at an authorized iPhoneOS 17+ SDK with `SDKSettings.json` and `usr/lib/libSystem.tbd`. The linker resolves the SDK's own stub using `-syslibroot`. Use Apple Developer Downloads for Xcode. With permission to use the SDK on your build setup, extract the iPhoneOS SDK from your Apple-supplied Xcode archive using an authorized extraction route. The Windows `iosc sdk extract` command documents extraction from a user-supplied Xcode XIP. Keep the SDK and its stubs private and follow Apple's applicable terms. The fixture's synthetic interface cannot support future system imports. [Apple Developer Downloads](https://developer.apple.com/download/all/) · [iosc source and SDK instructions](https://github.com/DiamondDeadMaw/iosc)
- LLVM uses Apache-2.0 with LLVM exceptions. Treat xcross and iosc as separate projects with their own toolchain requirements and licenses. xcross documents a Windows native toolchain with a Swift setup requirement. MetalCity uses the three LLVM binaries directly. [LLVM license](https://github.com/llvm/llvm-project/blob/llvmorg-21.1.8/llvm/LICENSE.TXT) · [xcross native toolchain](https://xcross.sh/docs/native-toolchain/)

## Build and package

From the repository root on Windows, set the LLVM bin path and run these commands. If running in a shell with a restricted execution policy, use a separate PowerShell process with `-NoProfile -ExecutionPolicy RemoteSigned -File <script> ...` for trusted local scripts.

```powershell
$env:METALCITY_LLVM_BIN = 'C:\Program Files\LLVM\bin'
.\tools\windows\check-toolchain.ps1
.\tools\windows\build-test-library.ps1 -OutputDir .\build\windows-ios
python -m unittest discover -s tools/windows -v
```

The optional SDK check uses `.\tools\windows\check-toolchain.ps1 -SdkRoot C:\SDKs\iPhoneOS18.5.sdk`. Pass the same option to the build script if you want to use that SDK for the test library.

Save `metalcity_test.dylib`, `build-manifest.json` and `macho-inspection.txt` from `build/windows-ios`. The manifest identifies the host, compiler and linker, target, SDK inputs, install name, dependencies, and hashes. The library is unsigned.

Push the feature branch when ready for review. The branch push starts **Windows iOS Toolchain Support** automatically. The same workflow supports a manual run with no inputs once GitHub registers it on the default branch. Download the `windows-ios-toolchain` artifact and extract `MetalCity-generic-unsigned.ipa` into `build/windows-ios`. The generic app includes the CPU Toolchain screen and the linked shader compiler. CI runs the packaging and simulator tests and packages the generic app. Build the fixture on Windows locally. Keep all game inputs and outputs out of GitHub.

```powershell
.\tools\windows\package-test-ipa.ps1 -GenericIpa .\build\windows-ios\MetalCity-generic-unsigned.ipa -Library .\build\windows-ios\metalcity_test.dylib -OutputIpa .\build\windows-ios\MetalCity-test-unsigned.ipa
```

The packager extracts into a private work directory, validates the unsigned app and ARM64 library, and preserves the original IPA. It embeds the dylib as the executable of a flat framework at `Payload/SSDProbe.app/Frameworks/MetalCityTest.framework/MetalCityTest`, with its own framework Info.plist and the matching `@rpath` install name. A prior unsigned copy at that exact path is replaced. Choose a new output filename for each packaging attempt. Packager limits are 4 MiB for the fixture and 2 GiB total uncompressed IPA content. [Apple embedded framework guidance](https://developer.apple.com/library/archive/technotes/tn2435/_index.html)

The generic build exercises the CPU probe independently of the optional Metal converter. For an additional combined regression test you can use the unsigned converter-enabled IPA built from the same commit by **Shader Subsystem CI**, with `enable_ios_converter` enabled, as the packager input. The packager preserves the other bundled files. Sign all nested code retained in that IPA.

## Sign, install and test

For the increased-memory request and final signature checks, see [iOS memory signing](IOS_MEMORY_SIGNING.md).

1. Use a developer signing identity and a provisioning profile valid for your iPhone and the app ID. The signer needs to sign the nested framework before sealing and signing the parent app with the same team. Keep the certificate, private key, passwords and provisioning profile local. The project still requests the increased-memory-limit entitlement. Check the effective entitlements against the profile and report any differences before proceeding with a different signing configuration. This CPU fixture requires no extra entitlement or JIT. [Apple platform code signing](https://support.apple.com/guide/security/app-code-signing-process-sec7c917bf14/web)
2. With your working SideStore setup, import `MetalCity-test-unsigned.ipa` into **SideStore → My Apps → +** as an independent app. This creates a signed standalone installation if the signer handles the nested framework correctly. Confirm Developer Mode and trust if prompted. Launch MetalCity from its own Home Screen icon. LiveContainer runs its guest inside a host and has a distinct signing and loading path. If you also test there, label that result separately. The shader-cache result used LiveContainer. [SideStore installation guide](https://docs.sidestore.io/docs/installation/install.html)
3. If you already manage an Apple-issued development certificate and matching profile on Windows, an alternative is to sign locally with zsign. Its Windows build instructions use Visual Studio, and `ZAppBundle::SignNode` in its source signs nested binaries and bundles before the containing executable. Supply your matching signing assets and profile-authorized entitlements, then install the signed output over USB with a current `ideviceinstaller` build. For either signer, verify the signing log covers the framework executable when logs are available. Device installation and successful `dlopen` validate the actual signing and loading route for this build. [zsign usage](https://github.com/zhlynn/zsign#usage) · [zsign signing source](https://github.com/zhlynn/zsign/blob/master/src/bundle.cpp) · [ideviceinstaller usage](https://github.com/libimobiledevice/ideviceinstaller#usage)

```powershell
# Example for a profile authorizing the project's requested entitlements.
$signingKey = 'C:\Signing\developer.p12'
$profile = 'C:\Signing\MetalCity.mobileprovision'
zsign.exe -f -k $signingKey -m $profile -e .\SSDProbe\SSDProbe.entitlements -o .\build\windows-ios\MetalCity-test-signed.ipa .\build\windows-ios\MetalCity-test-unsigned.ipa
ideviceinstaller.exe install .\build\windows-ios\MetalCity-test-signed.ipa
```

Replace the example credential arguments with private local paths. For an encrypted identity, follow the signer's password instructions without copying credentials into shared logs. Check for successful signing of both the framework executable and app. Keep the unsigned and signed IPAs as separate files.

4. On iPhone, under **CPU Toolchain**, tap **Run Windows-built ARM64 library test**. The expected log contains the framework path and installed SHA-256, `Library load: PASS`, `Symbol resolution: PASS`, the five expected and actual results, and `Native output validation: PASS, 5/5`. The diagnostic reports call and total time, footprint and process headroom. It requires no SSD connection. Signing changes Mach-O bytes, so compare the pre-signing packaged hash with the Windows build manifest and report the installed hash separately.
5. Also run **Run native code probe** and **Run native Metal compute check**. If using the converter-enabled artifact, run **Run cached translated shader** too. Use **Copy log**. For an issue, include the full iPhone log, iPhone model, iOS version, signing method and whether it was standalone, the workflow URL, `build-manifest.json`, `macho-inspection.txt` and the packager's JSON output. On CI failure include `windows-ios-toolchain.log`. On install or load failure include the exact installer or dyld error and any signing log with personal data removed.

### Troubleshooting

- **Missing tool or incompatible target** — Point `-LlvmBin` at the LLVM bin directory and finish the toolchain check before packaging. A real SDK link requires a compatible iPhoneOS SDK and linker.
- **ABSENT** — Check that the signed, repacked IPA was installed and the fixed framework path remains present. The generic CI IPA intentionally omits the Windows module.
- **LOAD FAIL** — For an issue, include the exact dyld string. For a signature or Team ID failure, inspect the signer logs and provision the app and nested framework correctly. A successful signing-tool run alone leaves device verification pending.
- **SYMBOL FAIL** — Check that the installed framework came from the validated build. `llvm-objdump --macho --exports-trie` must show `_metalcity_test_add`. The C symbol used by `dlsym` has no leading underscore.

## Next milestone and pinned upstream findings

The six-case BareMetalVI ABI v1 lift passed on the base iPhone 17. The ABI v2 synthetic fixture adds PE DIR64 relocations, two bounded indirect guest calls and a typed import. Windows passed 24 native x86-64 comparisons and packaged the unsigned ARM64 framework into the CI-built generic app. The signed iPhone run passed all eight ABI v2 cases. To reproduce it, use the same-commit generic IPA, then run `build-aot-runtime-fixture.ps1` and `package-aot-runtime-test.ps1` locally. [AOT runtime build and iPhone procedure](BAREMETALVI_AOT.md#build-install-and-test-abi-v2)

ABI v3 compiles a synthetic EXE and DLL independently, links both units into one ARM64 framework and records both PE hashes in its manifest. Windows verified native comparison, Mach-O inspection and archive packaging. CI passed and the signed iPhone 17 diagnostic passed 10/10 on iOS 27.3. [Multi-module build and iPhone procedure](BAREMETALVI_AOT.md#build-install-and-test-abi-v3)

The gitignored checkout of BareMetalVI-iOS is pinned to `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. Its Windows path runs `baremetal-recomp lift-split` from `tools/lift-win/lift_win.py::main`. `crates/baremetal-recomp/src/lift.rs::lift_part` and `lift_function` emit C, then the script compiles `tu_*.c`, `table.c`, and `rt_unit.c` with Clang 19.1.7 into `.o` files. It builds `rt_host.c` with `-DRT_MULTI` and links `librt.dylib` and per-image dylibs using `ld64.lld -dylib -arch arm64 -platform_version ios 17.0 17.0`. It generates system import stubs through `tools/ios/link_stubs.py`. The compiler version overlap makes our toolchain a candidate for synthetic lifted output. Imports, compiler flags, runtime ABI and multi-image linking still need tests. [Pinned Windows lift source](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/tools/lift-win/lift_win.py)

`crates/baremetal-recomp/src/rt.h` defines a 656-byte `Cpu` with sixteen general registers, low and high vector halves, guest GS base and fault RIP. Lifted C functions receive `Cpu *`. `IMG` holds the host address of the guest image base and `H(va)` converts preferred-base VAs into mapped addresses. `rt_image_add` binds a unit's image pointer and RVA function table. `rt_dispatch` resolves indirect guest addresses to lifted functions or import thunks. `rt_import_bind` supplies thunk addresses to IAT slots and the runtime marshals Windows x64 arguments to the native host ABI. `rt_call_guest` builds guest argument and stack state for callbacks. [Pinned runtime ABI](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-recomp/src/rt.h)

`crates/baremetal-rt/src/lib.rs::attach_unit` expects a mapped and relocated PE image, opens the signed unit and checks `rt_image_id` before registering it. `crates/baremetal-loader/src/native/image.rs::NativeImage::relocate` applies PE base relocations separately from normal Mach-O dyld fixups. `apps/baremetal-ios/src/lift.rs::open` uses normal `dlopen` for bundled libraries. Keep the two relocation domains distinct. Inspect generated imports explicitly and fail on unresolved guest targets in MetalCity's no-JIT design. The upstream fork declares GPL-3.0-or-later. Review exact reused files and third-party notices before reuse. [Pinned loader](https://github.com/Zapre/BareMetalVI-iOS/blob/e704259a1e9da89fb20d0daf8e182c8268bab8b3/crates/baremetal-loader/src/native/image.rs) · [BareMetalVI-iOS audit](BAREMETALVI_IOS_AUDIT.md)

Once the signed synthetic C library passes on iPhone, start with a synthetic x86-64 PE program and exercise generated C, guest register state, PE relocations, a fixed import and one indirect call on the same standalone path.


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](GUEST_LARGE_FILE_STREAMING.md)


The Xbox system-library fixture exercises three named Kernel32 timing APIs with the pinned BareMetalVI-iOS recompiler. [Named system library imports](XBOX_SYSTEM_LIBRARIES.md)

For private title diagnostics, build both PEs against their original AOT reports and package the shared framework into a generic IPA from the same feature revision. The packager can require the detailed pair interface in the app. [Paired packaging and SideStore steps](REAL_TITLE_COMPATIBILITY.md#dependency-and-crt-verification)

The [HLE integration](REAL_TITLE_COMPATIBILITY.md#hle-integration) adds an ignored inventory from the previous private report and can also use the existing 0.4.9 app with the detailed pair interface.

For the [consolidated runtime binding report](REAL_TITLE_COMPATIBILITY.md#runtime-binding-report), use `title_inspection.py package --require-runtime-report` with the matching generic IPA. The package check rejects older generic builds before writing an output archive.

The [latest paired preparation](REAL_TITLE_COMPATIBILITY.md#final-system-import-integration) uses the same packager and keeps the original generic app unchanged. When the rebuilt recompiler digest differs from the prior report, regenerate both private AOT reports with that compiler before preparing the pair.
