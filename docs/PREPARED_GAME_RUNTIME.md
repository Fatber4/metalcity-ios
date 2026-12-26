# Prepared synthetic game runtime

This guide covers the verified schema 2 short fixture. The schema 3 package uses the same Game Library association and runs the large-file guest. [Prepared streaming guide](PREPARED_GAME_STREAMING.md)

MetalCity iOS 0.3.0 adds a Game Library launch path for the existing BareMetalVI Guest SSD fixture. The locally repacked IPA embeds the ARM64 framework. A bookmark links the prepared title to a user-selected folder containing the synthetic 12,296-byte fixture. Game data stays outside the IPA.

## Preparation manifest

The packager writes `MetalCityPreparation.json` in the app bundle. Schema 1 continues to identify the older diagnostic package on Home. Schema 2 carries the following fields.

| Field | Supported value or meaning |
|---|---|
| `schemaVersion`, `kind` | `2`, `synthetic-guest-ssd` |
| `gameID`, `game` | Stable synthetic AppX identity plus display name, version and platform |
| `runtimeABI`, `entryPoint` | Guest SSD ABI `1` and `metalcity_guest_ssd_run` |
| `modules` | One `MetalCityGuestSSD` module, bundle ID `dev.metalcity.ssdprobe.guest-ssd` and unsigned SHA-256 |
| `requiredCapabilities` | Embedded ARM64 loading, bounded guest memory and the v1 guest SSD file import |
| `assetFile` | `metalcity-ssd-test.bin` in the selected folder |

Validation checks supported fields, rejects missing or repeated declarations, and confines module lookup to the known bundle path. The framework Info.plist and pinned build record must agree with the manifest. The unsigned digest ties the two preparation records together. iOS loading and same-team signing govern execution, with the existing loader logging the installed digest separately. The live ABI and entry symbols are checked after loading. The fixture requires no graphics or general Xbox system services and its capability list excludes them.

The external association is stored separately alongside the folder bookmark and stable title ID. Existing folder records still decode. Validation checks permission and fixture presence. Launch reopens the folder under security scope, uses read-only coordinated guest file access, and releases the scope and handles on return. A validated folder is a prerequisite for the test. The six guest checksums, rejected requests and cleanup determine the result. See the [guest file runtime](GUEST_FILE_IO.md) and [pinned recompiler sources and notices](BAREMETALVI_AOT.md#pin-and-source-audit).

## Windows preparation

After you publish `feature/prepared-game-runtime`, use **Guest SSD I/O CI** on that branch. No inputs are required. The Windows job tests the pinned BareMetalVI recompiler and the short Guest SSD fixture. The macOS job checks Python packaging, runs the focused simulator tests and uploads the unsigned generic app. Download `MetalCity-generic-unsigned.ipa` from `windows-ios-toolchain`. That artifact also includes the simulator result, build log and build metadata. The Windows job uploads `guest-ssd-windows-evidence`.

Use the pinned BareMetalVI-iOS checkout at `.external/research/BareMetalVI-iOS`, the existing Windows Rust and MSVC setup, and LLVM 21.1.8. Place the matching generic IPA at the path in `$ipa`, then run from the repo root.

```powershell
$llvmBin = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$ipa = 'C:\Users\Fatber\Downloads\windows-ios-toolchain\MetalCity-generic-unsigned.ipa'
$output = '.\build\windows-prepared-game'

powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\build-aot-fixture.ps1 -GuestSSDFixture -LlvmBin $llvmBin -OutputDir $output

python .\tools\windows\aot_guest_ssd.py package $ipa "$output\metalcity_guest_ssd.dylib" "$output\guest-ssd-build-manifest.json" "$output\MetalCity-prepared-synthetic-unsigned.ipa" --game-folder .\tools\windows\fixtures\synthetic-xbox-game

python .\tools\windows\aot_guest_ssd.py make-file $output
```

You can reuse the matching dylib and build manifest from a previous verified fixture build. Packaging preserves its input IPA. Choose a new output name if the prepared IPA exists. Run `make-file` only if the fixture file is absent. Copy the generated `metalcity-ssd-test.bin` into a dedicated folder on the test SSD. Keep the repacked IPA, native module and asset file local.

## Device acceptance

1. Install the generic IPA through **SideStore → My Apps → +**, launch from the Home Screen, and verify that Home reports preparation is required.
2. Install the locally prepared IPA through SideStore and launch it from the Home Screen. Confirm the synthetic title, version `1.2.3.4`, platform and synthetic launch status.
3. Connect the test SSD and open **Game Library → Associate external folder**. Select the folder containing the generated fixture and open the saved entry.
4. Tap **Validate**. Confirm that package and folder checks pass. Tap **Launch Test** and expect **Synthetic launch passed**.
5. In **Diagnostics → SSD Probe**, copy the log. It should show the package identity, live ABI and entry resolution, six checksum matches, zero live handles and allocations, and security scope release. Launch again to check repeat execution.
6. Relaunch the app, verify the entry is retained, and validate again. Try validation with the test SSD unplugged. Reconnect, reselect the folder if needed and confirm a successful repeat. To test incorrect contents, use a separate test folder and reselect the valid folder afterward.

Send the Actions URL, app build, device and iOS version, signing method, full copied log, packager JSON output and Windows build manifest. Include the build log and Mach-O report if preparation fails. Prepared synthetic launch passed twice on the base iPhone 17 with SideStore. Automatic reconnect recovery remains unverified. Actual titles still require their module ABIs, system imports and graphics integration.


## Device results

The base iPhone 17 on iOS 27.3, installed through SideStore, passed two prepared synthetic launches on commit `311407e`. The user selected the `MetalCitySSD` folder. The logs show the selected folder name and successful reads. They do not independently establish the physical storage location.

| Check | Observed result |
|---|---|
| Preparation | Schema 2, ABI 1, title `MetalCity.SyntheticXboxGame`, version `1.2.3.4` |
| Framework | Provenance, load, both symbol resolutions and ABI check passed |
| Guest I/O | 6/6 checksums, 5/5 read rejection checks, 59 imports per run |
| Cache | 2 hits, 4 misses, 2 evictions; 8 KiB payload limit |
| Cleanup | One handle opened and closed, zero live handles or allocations, zero resident cache bytes; security scope released |
| Memory | Sampled peak footprint 27.8 MB and 26 MB, minimum sampled headroom 3.27 GB in both runs |
| Access recovery | Saved access unavailable once; reselecting the folder allowed the second launch |

The Windows packager reported an 83,304-byte unsigned module with SHA-256 `cac763931e4547306ef3bd7e8ae2174389a96170f4094b7674f0b96484bba821`. The installed module logged 88,688 bytes and SHA-256 `9fd693a479010398358801ff8e67975eac56891640d7b5e7808f1a50b7789236`. Signing can change Mach-O bytes. The runtime provenance check passed; the installed hash is not a byte-for-byte match to the unsigned artifact.

The Windows build also reported passing native/lifted comparisons and ten injected failure cleanup cases. Clang emitted precedence warnings in the upstream generated `rt.h`; the build continued. These results cover the small fixture. Large-file streaming through the prepared launch path and automatic bookmark recovery after reconnect remain unverified. A next milestone can exercise bounded random reads and cache replacement on a multi-gigabyte test asset, with latency, memory and disconnect diagnostics. Real title startup and graphics integration remain separate work.
