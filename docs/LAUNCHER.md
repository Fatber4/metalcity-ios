# MetalCity iOS launcher

For a schema 3 package, associate or reselect the asset folder in Game Library, then use **Validate runtime**, choose **Quick** or **Sustained**, and start the streaming test. **Cancel active test** stops the worker cooperatively. **View results** shows the last run. [Prepared streaming guide](PREPARED_GAME_STREAMING.md)

MetalCity iOS opens to Home with Game Info and App Info, plus links to Game Library and Diagnostics. Shader Lab is available under Diagnostics. The library stores a display name and a folder bookmark for each entry. Folder checks acquire and release access for the duration of the check. If a folder is moved or access is lost, use **Reselect folder** on the entry. Assets remain at their original location.

Game Library supports a prepared synthetic launch test using the embedded Guest SSD framework. It validates the package and associated folder and delegates execution to the existing signed AOT loader. Real games still need supported title modules, system services and graphics. [Prepared runtime guide](PREPARED_GAME_RUNTIME.md)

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

1. For the prepared-game branch, follow the [prepared runtime guide](PREPARED_GAME_RUNTIME.md). The earlier launcher branch uses **Windows iOS Toolchain Support**. Both publish `MetalCity-generic-unsigned.ipa` in `windows-ios-toolchain`. For a local Mac build, see the [macOS tutorial](BUILDING_ON_MACOS.md).
2. Sign and install with SideStore and open MetalCity iOS from the Home Screen. The app display name is MetalCity iOS. The target, bundle identifier, IPA payload path and shader cache paths are preserved.
3. Open **Game Library**, add a synthetic test folder, and open its entry. Check the displayed name, folder access and launch readiness. Close and reopen the app and check the saved entry again. Verify that **Reselect folder** updates the location.
4. Open **Diagnostics → SSD Probe** and follow the [reconnect procedure](GUEST_LARGE_FILE_STREAMING.md). Use a test drive with no active writes. Confirm that the failed run cleans up its file handle and security scope, then reconnect and reselect the folder without restarting. Copy the full diagnostic log.
5. Open **Diagnostics → CPU and System APIs** for CPU, system bridge and named clock tests. Each optional module requires its matching local packaging step before signing. [Windows packaging](WINDOWS_AOT_TOOLCHAIN.md)
6. Open **Shader Lab** from Diagnostics. For DXIL-to-Metal conversion and the cache test, build **Shader Subsystem CI** with `enable_ios_converter` enabled. [Converter instructions](APPLE_METAL_CONVERTER.md)

Report the Actions URL, app build, device model and iOS version, signing method, and the copied logs for each test. The prepared synthetic launch passed twice on the base iPhone 17 with SideStore. Saved access required reauthorization once; see the [device results](PREPARED_GAME_RUNTIME.md#device-results).
## App version and build numbers

The app marketing version is set by `MARKETING_VERSION` in `SSDProbe/project.yml`. Advance it for milestones using major, minor and patch components. The checked-in `CURRENT_PROJECT_VERSION` is the fallback for local builds.

GitHub iOS build workflows use the full Git history count (`git rev-list --count HEAD`) as the build number. Each new commit on the same history increments it. Different branches can share a count and rebasing can change it. Use the Actions commit SHA to identify the exact source revision.

For a local Xcode build, pass `CURRENT_PROJECT_VERSION=$(git rev-list --count HEAD)` to `xcodebuild` to use the same numbering scheme.
