# Guest file I/O and external SSD streaming

Prepared streaming uses this same named file import, guest memory checks, handle table and block cache. The launcher checks the saved folder and minimum asset size before starting the large-file guest. [Prepared streaming guide](PREPARED_GAME_STREAMING.md)

A synthetic x86-64 PE requests named file operations through an import. BareMetalVI generates C from the PE. Windows builds that generated code and the file service into an unsigned iPhoneOS ARM64 framework. MetalCity runs it off the main thread after the user selects a folder in Files.

**WINDOWS VERIFIED** — The native PE and BareMetalVI-lifted host module matched for one- and two-block limits, including guest checksums, EOF and guest rejection cases. Injected access, media, cancellation, mutation, truncation and close errors released their resources. Windows linked and structurally inspected the iPhoneOS framework. The Python suite checks packaging with synthetic Mach-O inputs and rejects an older generic IPA that lacks the new diagnostic.

**CONFIGURED** — GitHub Actions will build the generic IPA on macOS and run the native file adapter's simulator tests with temporary files. **CI VERIFIED** and **DEVICE VERIFIED** remain pending for the guest SSD milestone. The simulator tests include a sparse file read above 4 GiB. The small physical fixture submits a beyond-EOF request above 4 GiB.

## ABI v1

The framework exports `metalcity_guest_ssd_version(void) -> u32` and `metalcity_guest_ssd_run(host, cacheBlocks, report) -> i32`. The app and framework share `SSDProbe/Sources/GuestSSDProbeABI.h`. The guest calls the Win64 named import `metalcity_guest_file.dll!metalcity_guest_file_call(u64 op, u64 a, u64 b, u64 c) -> u64`. A successful result occupies the low 63 bits. An error sets bit 63 and carries the status in the low bits.

| Op | Inputs | Successful result |
|---|---|---|
| 1 Allocate | `a = byteCount` | Guest arena offset |
| 2 Free | `a = guest arena offset` | 0 |
| 3 Open | `a = approvedFileID`, currently 1 | Opaque read-only handle |
| 4 Size | `a = handle` | File length in the signed 64-bit offset range |
| 5 Read at | `a = handle`, `b = 64-bit offset`, upper 32 bits of `c` = guest address, lower 32 bits = count | Actual bytes delivered |
| 6 Close | `a = handle` | 0 |
| 7 Get guest byte | `a = guest arena offset` | Byte from the live guest buffer |
| 8 Record checksum | `a = guest-computed value` | 0 |

Op 5 does not change a cursor. Requests crossing EOF succeed with a partial count. Reads at or past EOF return zero after validation. The guest sums bytes using op 7 and reports the result through op 8. The app compares each sum with the known external fixture pattern.

| Status | Meaning |
|---|---|
| 0 | OK |
| 1 | Invalid argument |
| 2 | Invalid guest address |
| 3 | Invalid destination range or request larger than 256 bytes |
| 4 | Invalid, closed, stale or wrong-type handle |
| 5 | File or approved ID missing |
| 6 | Arena or handle capacity exhausted |
| 7 | Unsupported operation |
| 8 | Host I/O failure |
| 9 | Access denied or rejected path type |
| 10 | File changed or unexpectedly truncated |
| 11 | Cancelled |
| 12 | Offset or integer overflow |

The codes and signatures belong to this MetalCity diagnostic. Win32 overlapped operations, Xbox exports, game files, writes, full filesystem emulation, game boot and D3D12.X processing are outside the milestone.

## Access, memory and cache

- The folder picker uses `asCopy: false`. The app holds its security scope until guest execution and descriptor cleanup finish. The scope is then released. Each run asks the user to select a folder without persisting bookmarks.
- `NSFileCoordinator` coordinates a read of the approved file. The app rejects redirected URLs. The adapter opens the selected directory and uses read-only `openat` with `O_NOFOLLOW` for `metalcity-ssd-test.bin`. It accepts a regular file. The guest supplies an ID and never receives a host path, descriptor or pointer.
- `pread` reads from the open file at a positional offset. Before every guest read, including cache hits, and after every cache fill, the host checks the named file's identity, length and timestamps. Removal, permission errors, replacement, truncation and read failures invalidate the cache once the filesystem reports them. Metadata checks cannot detect every concurrent content change. A provider can materialize its own data. Select the physical SSD in Files to establish the test location.
- The service validates the full destination against a live writable allocation in a 4 KiB arena. A 256-byte staging array leaves the guest buffer intact on a mid-read failure. Cancellation is cooperative between operations and cannot interrupt a provider or kernel call that is already blocked.
- The cache reserves two 4 KiB payload slots. The active limit is one block below 32 MiB of sampled process headroom and two blocks otherwise. Entries use the live file handle and aligned offset. Misses rotate through slots. Close or a detected error invalidates the entries. The log reports payload occupancy, hit and miss counts, evictions, bytes returned by the host read callback and bytes served by cache hits. OS buffering may contribute to the read rate. The shader cache remains separate.
- The fixture measures the guest file path. Use the existing SSD Probe for sustained throughput, power and thermal measurements.

## Research and reuse

- MetalCity reuses `mc_alloc`, `mc_range`, `mc_handle_open`, `mc_lookup` and `mc_close` from `tools/windows/fixtures/system_test_services.c`, the Win64 call-frame checks in `system_guest_bridge.c`, PE inspection and link helpers in `aot_runtime.py`, the framework loader in `WindowsARM64Diagnostic.swift` and the picker in `ContentView.swift`. MetalCity changes follow the project's GPL-3.0-only source license.
- BareMetalVI-iOS is pinned to `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, GPL-3.0-or-later. Its `crates/baremetal-recomp/src/rt_host.c` provides the `rt_dispatch` and `import_call` model. Its `crates/baremetal-hle/src/host_posix/files.rs` implements `CreateFileW`, `ReadFile` and `GetFileSizeEx` with Win32-facing handles, buffers and statuses. The probe uses MetalCity's arena and handle table without importing the upstream file HLE. The audit compares the fork with the original BareMetalVI compiler at `36930a80903423245552408fea77ebf63c233739`. Preserve upstream compiler and runtime notices when distributing derivative modules. [Pinned iOS fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [BareMetalVI source audit](BAREMETALVI_IOS_AUDIT.md)
- Xenia's Xbox 360 `src/xenia/kernel/xboxkrnl/xboxkrnl_io.cc` shows `NtCreateFile` and `NtReadFile` handling virtual filesystem objects and kernel-style status blocks. Reviewed on `master` for behavior. No code was copied, and an exact revision was unavailable from the accessible pages. [Xenia I/O source](https://github.com/xenia-project/xenia/blob/master/src/xenia/kernel/xboxkrnl/xboxkrnl_io.cc) · [Xenia BSD license](https://github.com/xenia-project/xenia/blob/master/LICENSE)
- Public Microsoft GDK guidance describes a shared subset of Win32 file APIs and distinct Xbox storage policies. Xbox export signatures and filesystem semantics need separate evidence. [Public GDK overview](https://learn.microsoft.com/en-us/gaming/gdk/docs/gdk-dev/intro/introduction) · [Xbox local storage](https://learn.microsoft.com/en-us/gaming/gdk/docs/features/console/storage/local-storage) · [Win32 file reads](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile)
- Apple documents folder scopes, coordinated access, bookmarking and provider behavior. [Directory access and bookmarks](https://developer.apple.com/documentation/uikit/providing-access-to-directories) · [File coordination](https://developer.apple.com/documentation/foundation/nsfilecoordinator) · [FileHandle reads and seek](https://developer.apple.com/documentation/foundation/filehandle) · [External storage in Files](https://support.apple.com/guide/iphone/external-storage-devices-iph95baac91f/ios)

## Build on Windows and test on iPhone

1. Publishing `feature/guest-ssd-io` starts **Guest SSD I/O CI** with no inputs. Manual dispatch is also available once this workflow exists on the default branch. Download `windows-ios-toolchain` from the matching commit and extract `MetalCity-generic-unsigned.ipa` to `build/windows-guest-ssd`. The Windows job uploads only text and JSON evidence in `guest-ssd-windows-evidence`.
2. From the repository root in PowerShell, with the pinned BareMetalVI-iOS checkout, MSVC and LLVM 21.1.8 available, run the following. Choose a new output name if the packaged IPA already exists.

   ```powershell
   $env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-fixture.ps1 -GuestSSDFixture -OutputDir build/windows-guest-ssd
   python .\tools\windows\aot_guest_ssd.py package .\build\windows-guest-ssd\MetalCity-generic-unsigned.ipa .\build\windows-guest-ssd\metalcity_guest_ssd.dylib .\build\windows-guest-ssd\guest-ssd-build-manifest.json .\build\windows-guest-ssd\MetalCity-guest-ssd-unsigned.ipa
   ```

3. Generate `metalcity-ssd-test.bin` with `python .\tools\windows\aot_guest_ssd.py make-file .\build\windows-guest-ssd`, then copy it to a dedicated folder on the SSD. Use the file already in that location if it was previously generated. It should be 12,296 bytes with SHA-256 `7adc5a2fb7dfc6ff86744efa2f8f1e7dd3ba640760a9683c2e78cfc9ea3c609c`.
4. Open **SideStore → My Apps → +**, select the locally packaged `MetalCity-guest-ssd-unsigned.ipa`, then launch MetalCity from the Home Screen. Connect the SSD, tap **Guest SSD I/O → Run guest SSD I/O test**, and choose the folder you created under that drive in Files.
5. Expect a framework load, runtime ABI 1, the 12,296-byte open, six matching guest checksums (420, 898, 420, 884, 662 and 0), five read rejections and a guest-validated double close. The default cache should log two hits, four misses, two evictions, 12,296 bytes read and 10 bytes served from cache. Confirm zero live handles and allocations, zero resident cache bytes and a security-scope release.
6. To test a missing file physically, rerun with an empty folder on the SSD. Record any physical permission loss or disconnect separately. Windows fault injection covers the failure handling reproducibly.
7. Send the Actions run link and artifacts if CI fails. After device testing, send the complete **Copy log** output, the phone model, iOS version, signing method, SSD model and filesystem, Windows `guest-ssd-build.log`, `guest-ssd-build-manifest.json`, `guest-ssd-macho.txt` and packager output. Keep the SSD file and generated executable modules local.

## Files for this milestone

| Area | Created | Updated |
|---|---|---|
| CI | `.github/workflows/guest-ssd-io.yml` | `.github/workflows/windows-ios-toolchain.yml` |
| iOS | `SSDProbe/Sources/GuestSSDDiagnostic.swift`, `GuestSSDFile.c`, `GuestSSDFile.h`, `GuestSSDProbeABI.h`, `SSDProbe/Tests/GuestSSDFileTests.swift` | `SSDProbe/Sources/ContentView.swift`, `SSDProbe/Sources/AOTProbe.h`, `SSDProbe/project.yml` |
| Windows tooling | `tools/windows/aot_guest_ssd.py`, `tools/windows/test_aot_guest_ssd.py` | `tools/windows/build-aot-fixture.ps1`, `tools/windows/ios_toolchain.py` |
| Fixtures under `tools/windows/fixtures` | `guest_ssd.s`, `guest_ssd_bridge.c`, `guest_ssd_native.c`, `guest_ssd_service.c`, `guest_ssd_service.h` | `system_test_services.c`, `system_test_services.h` |
| Documentation | `docs/GUEST_FILE_IO.md` | `README.md`, `PROJECT_SUMMARY.md`, `docs/XBOX_SYSTEM_API_BRIDGE.md`, `docs/BAREMETALVI_AOT.md`, `docs/WINDOWS_AOT_TOOLCHAIN.md` |

The working tree also contains the existing MSVC bootstrap fix in `tools/windows/build-system-api-test.ps1` and `tools/windows/build-aot-fixture.ps1`. The latter now also routes the guest SSD build through that bootstrap.


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](GUEST_LARGE_FILE_STREAMING.md)
