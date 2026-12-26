# Prepared game asset streaming

MetalCity iOS 0.4.0 adds a streaming profile to the prepared synthetic title in Game Library. The launcher validates the package and bookmarked folder, then runs the existing BareMetalVI-recompiled `guest_large_stream.s` PE through the signed `MetalCityLargeStream.framework`. It loads the framework from the app bundle. The fixture stays on the SSD.

## Runtime contract

| Field | Required value |
|---|---|
| Preparation schema and kind | `3`, `synthetic-guest-streaming` |
| Title | `MetalCity.SyntheticXboxGame`, fixture version `1.2.3.4`, Xbox Series X\|S |
| Module | `MetalCityLargeStream`, bundle ID `dev.metalcity.ssdprobe.large-stream`, unsigned SHA-256 |
| Runtime | ABI 1, `metalcity_guest_ssd_stream` |
| Named import | `metalcity_guest_file.dll!metalcity_guest_file_call`, signature `u64(u64,u64,u64,u64)` in AOT provenance |
| Capabilities | `embedded-arm64`, `bounded-guest-memory`, `guest-ssd-file-v1`, `file-offsets-64`, `bounded-block-cache`, `guest-streaming-v1` |
| External asset | `metalcity-large-stream.bin`, at least 4,294,971,392 bytes and four-byte aligned |

The preparation record and the pinned AOT provenance must agree on the unsigned framework digest. SideStore signing can change the installed Mach-O digest, which the loader records separately. Schema 2 retains its original short-fixture launch. An existing associated entry retains its bookmark because the synthetic title ID stays the same. Use **Reselect folder** if the saved location lacks the large fixture or requires authorization.

The guest queries the file size and reads fixed probes at zero, across and above 4 GiB, and near and beyond EOF. It then reads a seeded sequence with repeated offsets and computes checksums from guest memory. The host checks independently calculated values. The shared file service validates guest buffers, overflow, the file identity and the handle. It uses up to 8 KiB of active payload cache with a 4 KiB option and reduces the active limit to 4 KiB when starting process headroom is below 32 MiB. Fixed storage includes two 4 KiB slots, 2 KiB of staging and a 2 KiB guest allocation within a 4 KiB arena. Reads are bounded independently of total file size. The worker samples footprint and headroom and records thermal state before and after the guest. Logs report a fixed number of initial requests plus aggregate checksums, latency, throughput, cache and cleanup. File-provider bytes can include OS-cached reads.

The implementation reuses the AOT loader, file service, bounded cache, saved bookmark and deterministic generator documented in [Large-file guest streaming](GUEST_LARGE_FILE_STREAMING.md). The recompiler is BareMetalVI-iOS at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, GPL-3.0-or-later. Preserve upstream notices when distributing derived modules. [Pinned source and audit](BAREMETALVI_AOT.md#pin-and-source-audit)

## Build and package on Windows

1. Use **Guest SSD I/O CI** on the current branch with the default settings. Download `windows-ios-toolchain` from the matching run and extract `MetalCity-generic-unsigned.ipa` to `build/downloads`. That artifact includes the build log, result bundle and generic build metadata. `guest-ssd-windows-evidence` contains the Windows logs, PE and Mach-O reports, and provenance.
2. Connect a test SSD with a filesystem that supports files above 4 GiB. Create a dedicated test folder and replace the example drive path below if needed. The default fixture is fully written and needs 4,311,744,512 bytes of free space. You can generate on the PC and copy to the SSD if both have enough space. Choose a multiple of four at or above the minimum to change size. The generator rejects an existing output and checks free space. After a hard interruption, remove its named `.metalcity-large-stream.bin.*.partial` file after the writer exits. Keep the fixture and repacked IPA local.

```powershell
$assetFolder = 'E:\MetalCity Stream'
New-Item -ItemType Directory -Force -Path $assetFolder | Out-Null
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\generate-large-stream-test.ps1 -OutputDirectory $assetFolder -SizeBytes 4311744512
```

3. From the repository root, use the existing Windows Rust and MSVC setup, pinned BareMetalVI-iOS checkout and LLVM 21.1.8. Adjust the downloaded IPA path as needed. Choose a new output IPA name on each packaging retry.

```powershell
$llvmBin = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$ipa = '.\build\downloads\MetalCity-generic-unsigned.ipa'
$output = '.\build\windows-prepared-streaming'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\build-aot-fixture.ps1 -LargeStreamFixture -LlvmBin $llvmBin -OutputDir $output
python .\tools\windows\aot_guest_ssd.py package --large $ipa "$output\metalcity_guest_ssd.dylib" "$output\guest-ssd-build-manifest.json" "$output\MetalCity-prepared-streaming-unsigned.ipa" --game-folder .\tools\windows\fixtures\synthetic-xbox-game
```

The `--game-folder` argument supplies the project's AppX metadata. It is separate from the external asset folder. The generic IPA is preserved. CI checks the lifted guest with a deterministic provider and sparse-file bytes, validates packaging and runs focused simulator tests. Physical reads and signed guest execution need the iPhone procedure below.

## iPhone acceptance

1. In SideStore, open **My Apps**, tap **+**, and select `MetalCity-prepared-streaming-unsigned.ipa`. Open the installed app from Home Screen. Check version 0.4.0 and **Synthetic streaming test** in Game Info.
2. Connect the SSD and open **Game Library**. Tap **Associate external folder** or use **Reselect folder** on the saved entry. Select the folder holding `metalcity-large-stream.bin`. Confirm the external SSD toggle and tap **Validate runtime**.
3. Choose **Quick** and tap **Run quick streaming test**. With the default 2 KiB request, its caps are 1 MiB or 5 seconds. Check **View results** for schema 3, framework and ABI pass, 4 GiB crossing, returned bytes above 4 GiB, all checksums matching, cache hits and evictions, and cleanup.
4. Choose **Sustained** and tap **Run sustained streaming test**. The defaults are 30 seconds or 128 MiB of requests, whichever comes first. Confirm the same acceptance checks, sampled memory, thermal state and latency. Record whether the UI responds throughout.
5. Start a separate sustained run and tap **Cancel active test** while reads are active. Expect cancellation, no live handles or allocations, zero resident cache bytes and scope release. An outstanding OS or provider read may have to return before cleanup can finish.
6. On a test-only SSD with no active writes, start another sustained run and unplug during active reads. Wait for the I/O result and cleanup. Record the failure and errno if present. With the drive still disconnected, try **Validate runtime** and capture the message.
7. Reconnect and wait for the drive to appear in Files. Keep the app open and try **Validate runtime**. If access remains unavailable, use **Reselect folder**, validate again and repeat **Quick**. Record whether reconnect alone worked or required reauthorization. A test that finishes before unplugging does not establish disconnect behavior.

For an issue, include the Actions URL, app version and build, iPhone and iOS, signing method, SSD and adapter, each test log, Windows build log, packager JSON, manifest, and PE and Mach-O reports. **Diagnostics → SSD Probe → Copy log** includes launcher output. Keep the large fixture, framework binary and repacked IPA local.

## Verification

- **IMPLEMENTED**. Prepared launch, quick/sustained settings, validation, cancellation and result log. The source preserves the short fixture and standalone diagnostic.
- **WINDOWS VERIFIED**. The lifted guest passed the deterministic-provider and sparse-file checks across 4 GiB, both cache limits and the injected failure cases. Windows also linked and inspected the iOS ARM64 module.
- **DEVICE VERIFIED** on the base iPhone 17. Quick matched 512/512 checksums and Sustained matched 16,791/16,791 in 30 seconds. Both crossed 4 GiB. Sustained peaked at 38.5 MB footprint with 3.26 GB sampled headroom. Cancellation released handles, allocations and the security scope. The tester confirmed a physical disconnect and the recovery Quick run passed 512/512. The supplied logs leave the disconnect error and reauthorization details unknown. Automatic bookmark recovery and commercial execution remain unverified. [Build reference](https://github.com/Fatber4/metalcity-ios/actions/runs/51965999864)
