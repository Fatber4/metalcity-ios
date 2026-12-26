# MetalCity iOS launcher

MetalCity iOS opens to the game library, Diagnostics and Shader Lab. The library stores a display name and a folder bookmark for each entry. Folder checks acquire and release access for the duration of the check. If a folder is moved or access is lost, use **Reselect folder** on the entry. Assets remain at their original location.

Game launch is currently unavailable. A future preparation tool must supply a versioned runtime manifest and signed game modules packaged inside the app. The runtime will need to validate the manifest, module and ABI before acquiring the asset folder and starting guest services or the Metal backend. Diagnostic frameworks are synthetic fixtures. The library never loads executables from a selected folder.

## Consolidated baseline

Local main fast-forwarded from `89778d1` through the following feature tips. Every listed branch was integrated through that single ancestry chain.

| Branch | Integrated tip |
|---|---|
| `feature/windows-ios-toolchain` | `8164af1` |
| `feature/baremetalvi-aot` | `babf0d4` |
| `feature/aot-runtime-abi` | `52affe2` |
| `feature/aot-cross-module` | `f0a02dd` |
| `feature/xbox-system-api-bridge` | `49bcae5` |
| `feature/guest-ssd-io` | `bfa01ed` |
| `feature/large-file-guest-streaming` | `18b58e3` |
| `feature/xbox-system-libraries` | `67f2fa8` |

Persistent shader caching was already on main. The Win32 clock fixture passed on iPhone 17. Actual Xbox title imports remain pending. [Clock results](XBOX_SYSTEM_LIBRARIES.md)

## Build and test

1. After publishing the launcher branch, use **Windows iOS Toolchain Support** on `feature/metalcity-launcher`. It runs the library and guest file simulator tests and uploads `MetalCity iOS-generic-unsigned.ipa` in the `windows-ios-toolchain` artifact. For a local Mac build, see the [macOS tutorial](BUILDING_ON_MACOS.md).
2. Sign and install with SideStore and open MetalCity iOS from the Home Screen. The app display name is MetalCity iOS. The target, bundle identifier, IPA payload path and shader cache paths are preserved.
3. Open **Game Library**, add a synthetic test folder, and open its entry. Check the displayed name, folder access and launch readiness. Close and reopen the app and check the saved entry again. Verify that **Reselect folder** updates the location.
4. Open **Diagnostics → SSD Probe** and follow the [reconnect procedure](GUEST_LARGE_FILE_STREAMING.md). Use a test drive with no active writes. Confirm that the failed run cleans up its file handle and security scope, then reconnect and reselect the folder without restarting. Copy the full diagnostic log.
5. Open **Diagnostics → CPU and System APIs** for CPU, system bridge and named clock tests. Each optional module requires its matching local packaging step before signing. [Windows packaging](WINDOWS_AOT_TOOLCHAIN.md)
6. Open **Shader Lab** from Home or Diagnostics. For DXIL-to-Metal conversion and the cache test, build **Shader Subsystem CI** with `enable_ios_converter` enabled. [Converter instructions](APPLE_METAL_CONVERTER.md)

Report the Actions URL, app build, device model and iOS version, signing method, and the copied logs for each test. Launcher navigation, persistent folder access and physical reconnect through the new screens require device verification.
