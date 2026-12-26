# Large-file guest streaming and SSD reliability

The same recompiled large-file guest and file service are now available through a schema 3 prepared Game Library entry. Use the launcher-specific packaging and acceptance steps. The device results below describe the standalone diagnostic. [Prepared streaming guide](PREPARED_GAME_STREAMING.md)

On launcher builds, open **Diagnostics ? SSD Probe** for guest storage and reconnect tests. [Launcher guide](LAUNCHER.md)

The separate MetalCityLargeStream framework contains the BareMetalVI-recompiled `guest_large_stream.s` PE. It loads through the existing signed framework loader. The guest opens and queries the authorized file, issues positional requests through the same Win64 file import, sums little-endian 32-bit words from guest memory and closes the handle. The host checks every result against the absolute-offset fixture pattern. The quick and sustained tests run on a cancellable background task.

## Status and acceptance

### iPhone 17 evidence

On iOS 27.3 with a Kingston SA400S37/240G through a custom SATA to USB to USB-C adapter, quick streaming passed 512/512 checksums. Sustained streaming passed 17,228/17,228 checksums in 30 seconds, with 8 KiB peak cache, 30 MB sampled peak footprint and nominal thermal state at both ends. Cancellation after 4.9 seconds released resources. Unplugging returned errno 6 and cleanup succeeded. The maximum measured read latency before that error was 1.606 seconds. The interrupted read did not produce a checksum. The completed checksums matched. [Build and test baseline](https://github.com/Fatber4/metalcity-ios/actions/runs/51875311913)

Physical reconnect recovery passed on the picker-fix build. The user confirmed unplugging and reconnecting the SSD without restarting MetalCity. After the failed run reported errno 5 and released its scope, the picker reopened, the user reselected MetalCity, and the quick test passed 512/512 checksums and the 4 GiB crossing. The retry closed its handle and released the new scope. The simulator suite also includes a reopen test that rejects a missing path, closes the old descriptor and opens a replacement file. [Picker-fix commit](https://github.com/Fatber4/metalcity-ios/commit/18b58e3)

Use the IPA built from the picker-fix commit or a descendant. Run two quick tests without relaunching and cancel one picker before reopening it. Start sustained streaming, unplug the test SSD while reads are active and wait for the failure log, zero live handles and security-scope release. Reconnect and wait for the drive to appear in Files. Without relaunching MetalCity, run quick again, reselect the SSD folder and check for a new successful folder grant, open, checksum pass and cleanup. Return all logs and record the time between unplugging and reconnecting.

| Criterion | Evidence |
|---|---|
| Recompiled guest runs | Windows ran the lifted fixture. The signed iPhone 17 quick and sustained runs passed. |
| Authorized external SSD opens | The iPhone opened the 4,311,744,512-byte fixture from the reported external SSD folder. |
| Read across 4 GiB and seeded checksums | The iPhone passed the boundary and checksum checks. Windows passed with a deterministic provider and sparse-file bytes. |
| Cache budget and replacement | Both 4 and 8 KiB active limits passed on Windows with evictions. The iPhone sustained test used an 8 KiB peak cache with 22,599 evictions. |
| Invalid requests | The Windows and iPhone fixtures rejected invalid addresses, offset overflow, oversized requests, invalid handles and double close. |
| Cancellation and cleanup | The iPhone cancelled and released resources. Windows also confirmed cleanup under injected cancellation. |
| SSD removal and recovery | The iPhone reported an I/O error, closed the handle and released the scope. A fresh quick run passed after reconnecting and reselecting the folder in the same app session. |
| Responsiveness | Background worker and cancel button implemented. Physical responsiveness remains pending. |
| Regression | Original guest SSD native/lifted comparisons passed locally. Shader and CPU device regressions remain pending. |

The previous selected-folder guest SSD test passed 6/6 checksums and five read rejections on iPhone 17 with two hits, four misses, two evictions and complete cleanup. It used 8 KiB of cache and 59 imports in 1.810 ms. The framework loaded in 20.546 ms. Sampled footprint was 28.2 MB and process headroom was 3.27 GB. [Previous CI evidence](https://github.com/Fatber4/metalcity-ios/actions/runs/51872274864)

## Offset handling and memory

- The import uses unsigned 64-bit register values for file offsets. The C service checks each offset and its requested end against the signed 64-bit file-offset range before converting to Darwin `off_t`. File size stays 64-bit from `fstat` through the report and Swift log. Only the guest memory address and bounded length use 32-bit fields. File lengths and planned positions are four-byte aligned for the guest word checksum.
- Fixed probes read zero twice, just below and across 2 GiB and 4 GiB, starting at 4 GiB, and near, at and beyond EOF. Length and byte count are reported separately. An unexpected short cache fill is an error. Legitimate EOF returns a partial or empty result. Then a seeded generator selects offsets and periodically repeats the last request. The prefixes and first seeded reads are logged individually. Subsequent reads use aggregate counts, latency and the last request if a failure occurs.
- The service reuses read-only `openat`, `pread`, security-scoped access, file coordination, identity checks, the generation-tagged handle table and cache eviction. Closure, mutation, permission denial, I/O failure and cancellation release guest allocations and descriptors. The scope ends with the run. Cancellation takes effect between operations or after an outstanding kernel or provider call returns.
- Two fixed 4 KiB cache slots provide 4 or 8 KiB of active payload capacity, selected by settings and process headroom. There is a separate 2 KiB staging buffer and a 2 KiB guest allocation within the 4 KiB arena. Stream duration and logical bytes are both capped. The shader cache remains separate.
- Guest time, read latency, provider read time, cache lookup time, total time and framework load time are logged separately. Logical MiB/s uses guest-returned bytes divided by guest elapsed time. Provider byte counts include block fills and may reflect OS or provider caches. The physical SSD label records the user's selection. A folder UUID alone cannot establish storage provenance. Memory and thermal observations describe this diagnostic run only.

## Source references

- MetalCity reuses `guest_ssd_service.c` for file validation and caching, `system_test_services.c` for arena and handles, `GuestSSDFile.c` for Darwin positional reads, `GuestSSDDiagnostic.swift` for the framework loader and worker, `ContentView.swift` for picker, and `aot_guest_ssd.py` for building and packaging.
- BareMetalVI-iOS is pinned to `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, GPL-3.0-or-later. Reviewed `crates/baremetal-recomp/src/rt_host.c` (`import_call`, `rt_dispatch`) and `crates/baremetal-hle/src/host_posix/files.rs` (`CreateFileW`, `ReadFile`). MetalCity uses the generated recompiler output and its own file service. Preserve upstream notices when distributing derived modules. The original BareMetalVI baseline at `36930a80903423245552408fea77ebf63c233739` is compared in the existing audit. [Pinned iOS fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [Audit](BAREMETALVI_IOS_AUDIT.md)
- Apple documents folder grants, provider coordination, file positioning and sample-time memory headroom. The implementation uses explicit-offset POSIX reads and samples iOS pressure separately. [Folder access](https://developer.apple.com/documentation/uikit/providing-access-to-directories) · [File coordination](https://developer.apple.com/documentation/foundation/nsfilecoordinator) · [FileHandle](https://developer.apple.com/documentation/foundation/filehandle) · [Process headroom](https://developer.apple.com/documentation/os/os_proc_available_memory)

## Changed files

- iOS app and tests under `SSDProbe` update the picker integration in `ContentView.swift`, the shared runner in `GuestSSDDiagnostic.swift`, the C adapter and headers (`GuestSSDFile.c`, `GuestSSDFile.h`, `GuestSSDProbeABI.h`) and `GuestSSDFileTests.swift`.
- Under `tools/windows`, the new `fixtures/guest_large_stream.s` uses updated `fixtures/guest_ssd_bridge.c`, `fixtures/guest_ssd_service.c` and `fixtures/guest_ssd_service.h`. The updated build and packaging entry points are `build-aot-fixture.ps1` and `aot_guest_ssd.py`, tested by `test_aot_guest_ssd.py`.
- New `tools/windows/generate-large-stream-test.ps1`, `large_stream_data.py` and `test_large_stream_data.py` cover fixture generation. The existing `.github/workflows/guest-ssd-io.yml` adds the large-file build.
- This guide is new. The README, project summary and the existing Guest File I/O, Xbox System API Bridge, BareMetalVI AOT and Windows AOT Toolchain guides link to it.

## Windows and iPhone handoff

1. When authorized to publish, push `feature/large-file-guest-streaming`. This starts **Guest SSD I/O CI** with no inputs. Download `windows-ios-toolchain` from the same commit and extract `MetalCity-generic-unsigned.ipa` to `build/windows-large-stream`. CI uploads text and JSON evidence. It uses synthetic providers and sparse fixtures for boundary tests.
2. From the repository root in PowerShell, use the existing pinned Windows compiler setup.

   ```powershell
   $env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-fixture.ps1 -LargeStreamFixture -OutputDir build/windows-large-stream
   python .\tools\windows\aot_guest_ssd.py package --large .\build\windows-large-stream\MetalCity-generic-unsigned.ipa .\build\windows-large-stream\metalcity_guest_ssd.dylib .\build\windows-large-stream\guest-ssd-build-manifest.json .\build\windows-large-stream\MetalCity-large-stream-unsigned.ipa
   ```

3. Generate to a dedicated existing SSD folder. Replace the example path with your actual folder. The default writes 4 GiB + 16 MiB and requires at least that much free space and a filesystem supporting files over 4 GiB. If generating on the PC and copying afterward, allow the space on both drives. The writer uses bounded chunks and an exclusive temporary file. It publishes only a completed output. Interrupted processes can leave a named `.partial` file for manual removal.

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\generate-large-stream-test.ps1 -OutputDirectory 'E:\MetalCity Stream'
   python .\tools\windows\large_stream_data.py --offset 4294967292 --length 8
   ```

4. Open **SideStore → My Apps → +**, select the locally packaged `MetalCity-large-stream-unsigned.ipa`, then launch MetalCity from the Home Screen. In **Large-file guest streaming**, confirm the physical SSD selection if applicable. Tap **Run large-file guest streaming test** and choose the folder containing `metalcity-large-stream.bin`. Confirm the 4 GiB crossing, checksums, evictions, cleanup and security-scope release.
5. Run **Run sustained guest streaming test** with the defaults of 30 seconds or 128 MiB, whichever cap is reached first. Test cancellation on a separate run and check for zero handles and scope release. To test removal, use a test-only drive with no active writes, start another sustained run and unplug while it is active. Capture any I/O failure or delay and verify the app remains responsive and releases access after the call returns. Reconnect and verify that a new quick run works. A run that finishes before unplugging does not establish disconnect behavior.
6. Send **Copy log** output for the quick, sustained, cancellation and removal runs, the Actions link, the Windows build log, manifest, Mach-O report and packager output. Include sign/install method and iPhone/iOS/SSD details, plus the test settings and the elapsed point at which the drive was unplugged. Keep large files and generated frameworks local.
