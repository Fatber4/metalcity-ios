# Real-title compatibility analysis

The 0.4.28 iPhone 17 shared process registered eight reachable images, bound 659/1,186 ordinary imports, passed the Win32 and CRT binary SSD probe, and verified attach, reverse detach and cleanup for VCRuntime140, VCRuntime140_1 and the FidelityFX loader. The private audit tracks ordinary and delayed imports, checked lift evidence and all three reachable TLS plans. Full-title startup is gated by unresolved services, unchecked executable code and pending TLS callbacks. [Full-title audit and module results](FULL_TITLE_AOT.md#shared-crt-and-process-services-0428) · [Combined iPhone test](CONTROLLED_DLL_INITIALIZATION.md#combined-crt-and-process-services-0428)

The Windows 0.4.29 diagnostic adds checked CRT failure handling and binary writes under the guest `T:\` scratch drive. The 0.4.30 runtime verifies root-signature blob methods, checked formatting and the rebased XMem hook table. Guest threads still need independent guarded stacks, TLS setup, handles and teardown before thread creation can be bound. The title allocator wrappers have checked dispatch entries, while the indirect targets and allocation readiness remain unverified. [0.4.30 runtime results](FULL_TITLE_AOT.md#checked-formatting-graphics-and-xmem-services-0430)

In the Windows 0.4.31 diagnostic, XboxBvhBuilder resolves all 57 of its imports and remains gated by MSVCP140. The runtime verifies static TLS setup separately from real TLS callback invocation. Guest workers and title-owned allocation still require verified startup and teardown before more real entry points become eligible. [0.4.31 runtime results](FULL_TITLE_AOT.md#shared-synchronization-and-crt-services-0431)

The 0.4.32 diagnostic drives the Windows thread ABI through a synthetic lift and exercises normal return, explicit CRT exit, cancellation and joined teardown. Commercial worker imports still require integration with the shared process and module lifecycle. The wider allocator slice verifies additional code coverage while the actual indirect targets and heap ownership remain open. [0.4.32 runtime results](FULL_TITLE_AOT.md#supervised-workers-and-crt-services-0432)

The 0.4.33 fixture exercises lifted worker handle operations, FLS destructors, and ordered thread notices. The real runtime can balance explicit guest loader references to prepared images. Each image stays mapped until the supervisor tears down the session. [0.4.33 runtime results](FULL_TITLE_AOT.md#worker-teardown-and-module-lifetime-0433)

The 0.4.25 shared Windows session ran all three eligible DLL initializers together. The bounded compatibility layer now covers guest-owned realloc, per-thread errno, C-locale narrow character predicates and comparisons, checked UTF-16 length and duplication, and a performance-counter frequency matched to the guest clock. Native Windows differential tests validate the character operations. File and handle operations, guest thread creation and graphics retain their own unresolved classifications. [Shared startup results](FULL_TITLE_AOT.md#shared-guarded-dll-startup-0425)

Run the inventory locally from the repository root. Supply a fresh output directory outside the game folder.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\analyze-title.ps1 -GameDirectory 'E:\XboxGames\MyGame' -OutputDirectory '.\build\title-analysis'
~~~

The tool reads loose PE32+ EXE and DLL files and optional root AppX metadata. It records sections, imports, exports, relocations, TLS and exception directory presence. Malformed files are listed as errors. It writes title-report.json, title-report.md, imports.csv, modules.json, shader-summary.json and analysis.log.

Kernel32 clock functions have limited synthetic verification. Title exports are candidates for linking. Unknown ordinals require further investigation. The analyzer does not execute or translate modules. Instruction coverage, dynamic imports, delay imports and shader containers require further analysis. The shader summary records that limitation.

Reports contain local paths, symbol names and hashes. Review before sharing. Keep game files and reports local. The existing BareMetalVI-iOS AOT and on-device shader pipelines remain the production direction.

The focused Real Title Compatibility CI workflow runs synthetic Python tests and PowerShell syntax checks. The local main branch was fast-forwarded from 4c225a5 to 1bc3b2e through the launcher and prepared-streaming history. Feature branches remain available.


## Entry dependency tracing

The analyzer writes `dependency-report.json`. With one inventoried EXE it traces that entry automatically. With several, pass `-EntryModule` and the relative path of the intended EXE. Choose a fresh output directory for each run.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\windows\analyze-title.ps1 -GameDirectory 'E:\XboxGames\MyGame' -OutputDirectory '.\build\title-dependencies' -EntryModule 'game.exe'
~~~

The report orders imports by the shortest static module depth from the entry and the number of referring modules. It follows named and ordinal exports through bounded local forwarder chains, reports cycles, and refuses ambiguous module names. Resolution records include their source, chain and terminal RVA where available. It records preferred bases, image sizes, entry RVAs, IAT slots, TLS directories, relocations and exception metadata for reachable modules. These are preparation requirements. The diagnostic does not allocate guest address ranges, write IAT entries or initialize TLS and unwind state for arbitrary modules. Runtime search order, dynamic imports, delay imports and actual startup call order require separate verification.

The profile API-set clock names are candidates for the existing synthetic clock bridge. The analyzer leaves the Xbox contract mapping unverified and keeps other API sets separate. [Windows API-set model](https://learn.microsoft.com/en-us/windows/win32/apiindex/windows-apisets) ? [Microsoft API-set reference](https://learn.microsoft.com/en-us/uwp/win32-and-com/win32-apis)


## Resolver integration and upstream review

The resolver extends the existing MetalCity PE inventory. It reuses the inventory's RVA-to-file mapping and passes the current ABI v3 fixture through a preflight that compares the resolver's export RVA and parsed IAT slot with the existing strict AOT fixture parser. The runtime keeps its verified two-module registry, relocations and typed dispatch.

- The existing BareMetalVI-iOS pin is e704259a1e9da89fb20d0daf8e182c8268bab8b3. The audit covered the PE model, the native loader's export lookup and forwarder handling, image relocation and TLS templates, and the recompilation host's module registration and typed dispatch. The resolver applies the same separation of provider, symbol and address at preflight. It imports no new upstream source. The build still uses the pinned recompiler and retains its existing GPL attribution. [Pinned fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) ? [AOT source audit](BAREMETALVI_AOT.md#pin-and-source-audit)
- The original BareMetalVI documentation describes its native loader and generated import handlers. VIvid describes its macOS Rust host, while LARP and XCL target Windows. These projects informed the separation of static resolution from host-specific execution. No new code or system alias tables were taken from them. Public GDK samples describe supported developer APIs and leave the console API-set schema unverified. [BareMetalVI architecture](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/architecture.md) ? [VIvid](https://github.com/Deya012/VIvid) ? [LARP](https://github.com/larp-more-better/larp-more-better) ? [XCL](https://github.com/xcl-dev/xcl) ? [Public GDK samples](https://github.com/microsoft/Xbox-GDK-Samples)
- Import/export table handling and forwarder syntax follow Microsoft's PE format. The versioned profile-contract entries remain candidates for the known synthetic Kernel32 handlers. Unknown system imports remain unresolved and no success stubs are installed. [PE/COFF format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)

**Validation workflow.** Run **Real Title Compatibility CI** for the synthetic parser, linked PE fixtures, native Windows forwarded-data check and PowerShell syntax. **BareMetalVI AOT Subsystem CI** covers the existing lifted ABI comparisons, including the ABI v3 preflight. The linked synthetic data fixture has its own native Windows check. Lifted general forwarders, IAT binding for arbitrary modules, TLS callbacks and unwind handling remain future runtime work.

Both resolver workflows passed at `bd6d74e`, including the reusable macOS generic IPA job. [Real Title Compatibility CI](https://github.com/Fatber4/metalcity-ios/actions/runs/51974534040) · [BareMetalVI AOT Subsystem CI](https://github.com/Fatber4/metalcity-ios/actions/runs/51974690882)

### Local Windows evidence

LLVM 21.1.8 built a synthetic EXE and three DLLs at distinct preferred bases. Static analysis resolved the named import through two forwarders to an ordinal-only data export, found the intermediary DLL's ordinal import, and identified the leaf DIR64 relocation. A child process checked that the Windows loader returned the same forwarded data address and relocated the stored pointer. An overwritten terminator at the end of the export directory was rejected. Separate synthetic records verified missing modules, missing exports, cycles and depth limits.

The existing AOT fixture comparisons passed on Windows. ABI v1 matched 134 cases, ABI v2 matched 24 cases, and ABI v3 matched eight cases plus nine dependency rejections. ABI v3 used the new resolver only for preparation. The new forwarder fixture has no lifted execution result.

## Controlled title inspection

Windows matched the original PE to the prior AOT report and regenerated the lift with the same compiler binary and function list. The original framework used an analysis install name and exported only the lifted unit. The inspection framework relinks that lift with a private host entry point and the bounded mapped image. Its Mach-O validation requires thin iPhoneOS ARM64, minimum iOS 17, the diagnostic export, and absence of native initializer and terminator records. The earlier report lacked a recorded framework digest. Preparation records the observed prior framework digest and fresh generated-source digests for comparison.

The adapter uses the existing MetalCity PE inventory and the pinned BareMetalVI-iOS `e704259a1e9da89fb20d0daf8e182c8268bab8b3` `rt_host.c` registry, `rt_image_add` and `lookup`. The upstream `native/image.rs::relocate` informed the DIR64 checks. The probe projects image RVAs into one bounded non-executable buffer and verifies current values against a Windows-generated fixup plan. PE section flags classify mappings for inspection. The adapter does not install a guest thread, dispatch any guest function, run TLS callbacks, or invoke the DLL entry point. Backing storage and the runtime lookup table are released on return. [Microsoft PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)

The local build found 17 DIR64 fixups, 60 discovered functions, five code exports and 22 import slots. Static resolution classified three local export candidates, one Windows clock API-set candidate and 18 unverified API-set mappings. No provider or verified Xbox signature is available in this one-module diagnostic, so the import slots remain unbound. The selected PE has no static TLS directory and contains 552 bytes of exception metadata. Thread isolation on separate host threads, Win64 unwind and initialization remain open. The private report lists original and reference-rebased values. The iPhone diagnostic reports counts, stage durations and memory samples taken before and after the synchronous inspection.

ABI 1 is **DEVICE VERIFIED** on iPhone 17. The inspection returned status 0, one registered image, 17 verified relocations, 22 inspected imports, zero bindings, 60 mapped functions and zero live allocations. Footprint was 26.6 MB before and 27.3 MB after, sampled headroom was 3.27 GB and the diagnostic took 30.699 ms.

That result applies to the reported ABI 1 build from the controlled-loading milestone (`8669872`). The latest repeat and ABI 2 device verification are pending. To repeat ABI 1 independently, use the previously prepared ABI 1 IPA and run **Inspect prepared title module**. The ABI 2 button reports registration, relocation, import inspection and function mapping in the same run as binding, so one ABI 2 IPA can repeat those checks and add binding coverage for its own build.

## Typed import verification

**DEVICE VERIFIED** for the ABI 2 diagnostic at `f8ad3f1`. Two runs loaded the framework, registered one image, verified 17/17 relocations and inspected 22/22 imports. Both bound 1/22 imports with zero invalid bindings, mapped 60/60 functions and 5/5 code exports, and reported zero live allocations or handles. Initialization was blocked. The runs took 29.197 ms and 4.516 ms, with 3.27 GB sampled headroom. The log verifies binding and registry checks. The copy handler has yet to be verified through guest dispatch.

ABI 2 uses the pinned BareMetalVI-iOS RT_MULTI registry in `rt_host.c`. Lifted indirect imports read an IAT value and call `rt_dispatch`. The diagnostic uses `rt_import_bind` to obtain a dispatch token, checks the token against `rt_import_name` and the registry entry, then drops the registry entries and disposable image at teardown. The IAT holds a token rather than an ARM64 callback address.

The first adapter implements the named Windows CRT memory-copy signature for nonoverlapping ranges within the registered image. Its Win64 inputs are RCX, RDX and R8, and it returns the destination in RAX. The destination must be writable and nonexecutable, and the source must be readable. Out-of-policy ranges return zero. Guest stacks and heaps need separate validation before execution. [Microsoft CRT reference](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/memcpy-wmemcpy) · [Win64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention) · [PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)

BareMetalVI and VIvid are architectural references. Larp's public repository was available for review. The requested xcl source URL was inaccessible during review. The adapter uses the existing pinned host and project-owned code, with upstream attribution retained. Local exports require a registered provider with a verified ABI. Ordinals and forwarded exports stay unresolved in this diagnostic. The private report lists each slot and its binding eligibility.

The version 2 private report records the original PE digest, preparation identity, per-slot evidence and planned eligibility. Its bound and binding-failure fields remain unknown until the device runs. The synthetic Windows AOT test prepares and packages a project-owned PE with four supported names and one unresolved name. A separate Windows test invokes the shared C callbacks with controlled inputs, including native Windows FILETIME and process ID values. It checks Win64 output and return registers, invalid addresses, section boundaries, alignment, counter overflow and copy overlap. The previous ABI v1/v2/v3 native-versus-lifted comparisons pass locally. Actual RT_MULTI binding and teardown for the updated providers still need the device run.

### Bounded system providers

The pinned BareMetalVI-iOS HLE at `e704259a1e9da89fb20d0daf8e182c8268bab8b3` supplies the semantic reference. The process and counter functions live in `crates/baremetal-hle/src/host_posix.rs`. Its `lookup` routes Windows core API sets. The UTC implementation lives in `host_posix/system.rs`. MetalCity adapts only exact pairs in its provider table, with public Win32 signatures and Windows loader evidence. The broad upstream alias matcher stays outside this diagnostic. The [public GDK overview](https://learn.microsoft.com/en-us/gaming/gdk/docs/gdk-dev/intro/introduction) describes a shared Win32 subset across gaming platforms.

| API | Diagnostic behavior |
|---|---|
| [QueryPerformanceCounter](https://learn.microsoft.com/en-us/windows/win32/api/profileapi/nf-profileapi-queryperformancecounter) | Writes 64-bit monotonic nanoseconds to an aligned, writable image slot and returns a Win32 BOOL. Invalid destinations return zero. Future frequency support must use the same 1 GHz scale. |
| [GetSystemTimeAsFileTime](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemtimeasfiletime) | Writes UTC in two 32-bit words with four-byte alignment. Invalid destinations receive no write. The void callback preserves RAX. |
| [GetCurrentProcessId](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getcurrentprocessid) | Returns the current host process ID as a Win32 DWORD, following the pinned HLE's single-process convention. |

The local real DLL build classified all 22 slots. The manifest plans four bindings and leaves 18 unresolved. The unresolved slots need a guest module registry and last-error state, guest heap and CRT lifecycle, thread identity, a compatible interlocked-list layout, RTTI ownership, or Win64 exception and unwind support. The exact slot data and blockers stay in the local private report.

### Two-image recompilation

The optional second image uses the same pinned `lift-split` compiler as the primary. Windows checks both input hashes against their prior AOT reports and confirms both function inventories. It namespaces the dependency's generated symbols and links both units into one signed-framework payload with a single `RT_MULTI` host. The two backing images are registered separately. Same-module host adapters still use import tokens. A verified dependency export uses its guest address, following `baremetal_loader::native::dll::WithTitleDlls` and the target lookup in `rt_host.c`. Forwarded or missing exports remain unresolved.

**DEVICE VERIFIED** for the paired build with the dispatch-table registration fix. The base iPhone 17 passed twice through the older ABI 2 entry point. Both runs registered the primary image, verified 17/17 DIR64 relocations, mapped 60/60 functions and 5/5 code exports, and bound 6/22 imports. There were 16 unresolved imports, zero invalid bindings, zero live allocations or handles, and 3.27 GB of minimum sampled headroom. The second run took 3.859 ms. The probe leaves DLL entry points, TLS callbacks and guest exports disabled.

The separate dependency report passed twice using the `0.4.7 (80)` generic app from `52335d0` repacked with the registration fix. Both runs returned status 0. The dependency registered 1/1 images, verified 192/192 DIR64 relocations, mapped 304/304 functions and 68/68 code exports, and bound 3/41 inspected imports. The primary repeated its 6/22 result, including two bindings to lifted dependency exports. Both runs bound 9/63 combined imports, with 54 unresolved, zero invalid bindings, and zero live allocations or handles after cleanup. Minimum sampled headroom was 3.27 GB in both runs. Framework load times were 17.025 ms and 0.283 ms. The full diagnostic took 30.001 ms and 5.235 ms.

Use the existing `prepare` command with two more arguments after `--dependency`. Supply the second DLL and its prior local AOT report directory. Use a fresh output directory. Package as usual. The existing ABI 2 app can test the primary counts from the paired framework. The app built from this branch also logs dependency registration, relocation, function and export mapping, binding and unresolved imports.

After the feature is published, manually dispatch **Windows iOS Toolchain Support** on the feature branch with default inputs. Download `MetalCity-generic-unsigned.ipa` from the `windows-ios-toolchain` artifact. Save it as `build/MetalCity-generic-unsigned.ipa`. Use the same compiler cache as the prior AOT run and an x64 Visual Studio Developer PowerShell.

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:CARGO_TARGET_DIR = (Resolve-Path .\build\loader-abi-v3\cargo).Path
$OriginalDll = 'E:\path\to\local-title.dll'
$PriorAotDirectory = '.\build\title-aot\your-prior-run'
$BindingDirectory = '.\build\title-inspection\system-imports-device'
python .\tools\windows\title_inspection.py prepare $OriginalDll $PriorAotDirectory $BindingDirectory
python .\tools\windows\title_inspection.py package .\build\MetalCity-generic-unsigned.ipa $BindingDirectory "$BindingDirectory\MetalCity-title-binding-unsigned.ipa"
```

Choose a fresh binding output directory for each prepare run. The packager checks the unsigned framework digest and rejects a generic app missing the ABI 2 entry point marker. SideStore signing can change the installed digest. The device checks the embedded manifest identity against the framework's compiled identity.

Import the output through **SideStore → My Apps → +**, then open the standalone app. Tap **Diagnostics → CPU and System APIs → Verify prepared module imports** twice. Both runs should report ABI 2, status 0, 22 inspected, four bound, 18 unresolved, zero invalid bindings and zero live allocations or handles. Return both complete log blocks, including the binding verification, unresolved count, readiness, load and binding timings and memory readings, plus iPhone model, OS and signing method. Keep the private per-slot report and generated files local.

## Dependency and CRT verification

The detailed paired interface reports the primary and dependency images independently. It shows each temporary guest base, relocation and mapping results, imports, and cleanup, then reports combined binding totals. Both images share one framework load and one exclusive RT_MULTI session. Registration rejects overlapping ranges. A cross-module IAT value must point to a named code export in the live dependency mapping and resolve to its lifted dispatch entry. Cleanup removes both images and their import tokens. The prior single and paired entry points remain available for older apps.

The [pinned BareMetalVI-iOS source](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) supplies `rt_host.c` and the lifter. Its `native::dll::WithTitleDlls` and `baremetal_rt::attach_unit` inform image ownership. The CRT adapters follow `host_posix/ucrt/heap.rs` and `host_posix/ucrt/string.rs`. MetalCity adapts their semantics to its checked ranges and session-owned allocations. The named heap adapters allow up to 64 live allocations and 1 MiB total, verify alignment and multiplication, and free only exact owned pointers. `strncmp` compares unsigned bytes within the registered images or live heap blocks. The Windows differential fixture calls all four APIs from a project-owned PE and its lift, with additional tests for overflow, bounds and cleanup. The guest thread does not yet expose CRT errno or new-handler modes. [Microsoft CRT reference](https://learn.microsoft.com/en-us/cpp/c-runtime-library/crt-library-reference) · [Win64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention)

The pinned fork's loader and HLE cover broader behavior through their own module, thread, synchronization and handle state. BareMetalVI and VIvid remain architecture references. Larp's public repository provided no verified replacement for these bounded providers. The requested xcl source URL was inaccessible during review. Public GDK material describes the development API and does not verify aliases for these console imports. No external HLE source was copied into the provider adapters. Continue to retain the pinned GPL-3.0-or-later source and notices for builds that link it. [BareMetalVI](https://github.com/BareMetalVI/BareMetalVI) · [VIvid](https://github.com/Deya012/VIvid) · [Larp](https://github.com/larp-more-better/larp-more-better) · [Public GDK](https://github.com/microsoft/GDK)

**DEVICE VERIFIED** — The 0.4.9 detailed diagnostic passed twice on iPhone 17. Both runs returned status 0, with 8/22 primary and 7/41 dependency bindings, 2/2 cross-module targets, 48 unresolved imports and zero invalid bindings. Both images registered at distinct guest bases and verified all 209 relocations, 364 function mappings and 73 code exports. Cleanup reported zero live allocations or handles. Minimum sampled headroom was 3.27 GB. Diagnostic times were 32.000 ms and 5.073 ms. Initialization remains blocked. These checks verify binding targets and mappings. Guest execution of the real DLLs remains pending.

| Image | Slots | Planned bindings | Unresolved | Cross-module targets |
|---|---:|---:|---:|---:|
| Primary | 22 | 8 | 14 | 2 |
| Dependency | 41 | 7 | 34 | 0 |
| Combined | 63 | 15 | 48 | 2 |

Remaining primary requirements include module lookup and loading, guest thread identity, interlocked list layout, CRT startup and shutdown, and exception filtering. The dependency also needs guest unwind and context records, last-error and process state, critical sections, interlocked lists, FLS, pointer encoding, and additional CRT conversion, formatting and failure behavior. Forwarders, ordinal or data bindings without verified identity and type, and API-set names outside the exact provider list require additional evidence. The Windows preparation report keeps each slot, signature evidence, provider and blocker under the ignored build directory. Real DLL initialization, TLS callbacks and guest calls stay disabled.

### Package and test the detailed report

After publication, manually run **BareMetalVI AOT Subsystem CI** on `feature/dependency-import-resolution` with its defaults. The Windows job tests synthetic fixtures and the macOS job builds and tests the generic app. Download `MetalCity-generic-unsigned.ipa` from the `windows-ios-toolchain` artifact. **Windows iOS Toolchain Support** can also produce that artifact on its own with default settings.

Use an x64 Visual Studio Developer PowerShell from the repository root. Supply the original files and their complete prior AOT reports. Use the same compiler cache as the prior lift.

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
$env:CARGO_TARGET_DIR = (Resolve-Path .\build\loader-abi-v3\cargo).Path
$PrimaryDll = 'E:\path\to\primary.dll'
$DependencyDll = 'E:\path\to\dependency.dll'
$PrimaryAot = '.\build\title-aot\primary-report-directory'
$DependencyAot = '.\build\title-aot\dependency-report-directory'
$GenericIpa = '.\build\generic-pair\MetalCity-generic-unsigned.ipa'
$OutputDir = '.\build\title-inspection\dependency-device'
python .\tools\windows\title_inspection.py prepare $PrimaryDll $PrimaryAot $OutputDir --dependency $DependencyDll $DependencyAot
if ($LASTEXITCODE -ne 0) { throw 'Paired title preparation failed' }
python .\tools\windows\title_inspection.py package $GenericIpa $OutputDir "$OutputDir\MetalCity-title-dependency-unsigned.ipa" --require-pair-diagnostics
if ($LASTEXITCODE -ne 0) { throw 'Paired IPA packaging failed' }
```

Supply a fresh output directory for each preparation. The packager validates the unsigned library digest and both entry points. The `--require-pair-diagnostics` flag requires a generic app that can display the detailed pair report. SideStore signing can change the framework digest. The embedded manifest identity must still match the value compiled into the framework.

Install the local IPA in **SideStore → My Apps → +**, open it from the Home Screen, then run **Diagnostics → CPU and System APIs → Verify prepared module imports** twice. Compare each module against its manifest counts. Expect status 0, distinct guest bases, both registration checks, the combined binding totals, and zero remaining allocations or handles. Initialization should report blocked. Return both complete **Title inspection** logs, including load, registration, relocation, mapping, binding and diagnostic timing, both guest bases, cross-module results, footprint and headroom. Include the app build, device model, iOS version and signing method. Keep the IPA, reports and original inputs local.

## HLE integration

The private 0.4.9 reports contain 48 unresolved slots in 47 unique DLL and symbol pairs. Both modules request the same thread ID API under the same contract. The inventory stores every requesting module and IAT RVA, provider and signature evidence where available, and the remaining blocker. This command reads the previous paired report and writes the local inventory.

```powershell
python .\tools\windows\title_inspection.py inventory .\build\title-inspection\dependency-import-resolution\private-inspection.json .\build\title-inspection\hle-inventory\0.4.9-missing.json
```

The new adapters use the existing RT_MULTI call and image registries. `GetCurrentThreadId`, `GetLastError` and `SetLastError` use the owned guest TEB in the active `rt_thread_init` context. The DWORD setter preserves RAX and discards the upper 32 input bits. `GetCurrentProcess` returns the Win64 pseudo handle and reserves no live handle slot. `RtlPcToFileHeader` uses the registered guest image ranges and checks the writable result pointer. Pinned upstream returns zero for a miss and permits an omitted output pointer. These adapters consume existing state. They do not bring in the general Rust loader, HLE handle registry, or exception machinery.

The reference at `e704259a1e9da89fb20d0daf8e182c8268bab8b3` was verified in the local checkout. Original BareMetalVI places these services in its Rust HLE. LARP documents a Windows x64 compatibility host, and MetalVI currently documents Wine hosting. Neither supplied an adapter for the pinned iOS C dispatcher. VIvid's public overview did not identify a matching bounded implementation. The requested XCL URL and the pinned fork revision URL were inaccessible through the web lookup. Microsoft documents the Win32 contracts used in the tests. The public GDK and samples provide platform context. [Original BareMetalVI](https://github.com/BareMetalVI/BareMetalVI) · [LARP](https://github.com/larp-more-better/larp-more-better) · [MetalVI](https://github.com/Aoody743/MetalVI) · [VIvid](https://github.com/Deya012/VIvid) · [Public GDK](https://github.com/microsoft/GDK) · [Xbox GDK samples](https://github.com/microsoft/Xbox-GDK-Samples)

The updated binding plan covers **9/22 primary** and **12/41 dependency** slots. Five new handlers account for six slots. This leaves **42 unresolved slots and unique pairs**. The private inventory found corresponding upstream handler or dispatch symbols for all 42, so the remaining work is adaptation and semantic testing. This includes module loading and lookup, shared FLS and synchronization, CRT startup and shutdown, and unwind, exception, process and environment services. Presence of an upstream dispatch symbol alone does not establish semantic completeness or verified console aliases.

Windows runs the exact adapters from a project-owned lifted guest and compares the result with native Win64. A host test covers stale thread context, isolation between two synthetic TEBs, DWORD width, and valid, unaligned, read-only and missing image lookup cases. All 49 Windows tests passed. AOT ABI v1, v2 and v3 passed 134, 24 and 8 native comparisons respectively. The upstream-runtime fixture also built. Windows built and validated both synthetic and private real-pair IPA archives. The installed real-title diagnostic continues to inspect both IATs without executing either DLL. CI and device execution for this milestone remain pending.

Use the [paired packaging procedure](#package-and-test-the-detailed-report) on `feature/baremetalvi-hle-integration` with a fresh output directory. The downloaded 0.4.9 generic app can also display this framework through the existing detailed interface. Dispatch **BareMetalVI AOT Subsystem CI** to test the source and build a matching generic IPA after publishing the branch. Use the `windows-ios-toolchain` artifact. Run **Verify prepared module imports** twice on iPhone. For the real pair expect status 0, 21/63 bound, 42 unresolved, 2/2 cross-module targets, zero invalid bindings and cleanup counts of zero. Send both full logs with the app build and signing method. Keep the private inventory, generated framework and IPA local.

**DEVICE VERIFIED** — The initial HLE batch returned status 0 twice on iPhone 17. Both runs bound 9/22 primary and 12/41 dependency imports with 42 unresolved and zero invalid bindings. The diagnostic verified 209/209 relocations, 364/364 function mappings and both cross-module targets. Cleanup reported zero live allocations and handles. The larger sampled footprint was 34.2 MB and the minimum headroom was 3.26 GB. Times were 31.836 ms and 3.882 ms. Initialization stayed blocked.

## Shared system services

The private inventory deduplicates unresolved slots by normalized DLL and exact symbol or ordinal. The device-verified baseline has 42 unresolved slots and 42 distinct identities. Each inventory record includes its requesting image and IAT RVA, known provider and signature evidence, upstream source locations, and the remaining blocker. Generate the inventory with the `inventory` subcommand shown above, using the latest private report as input.

**IMPLEMENTED** — The shared services batch adapts four handlers from BareMetalVI-iOS at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`.

| API group | Upstream source | Runtime scope |
|---|---|---|
| `InitializeSListHead`, `InterlockedPushEntrySList`, `InterlockedFlushSList` | `crates/baremetal-hle/src/host_posix/system.rs` under the same names | A locked two-word header with 16-byte alignment and checked guest addresses. The matching HLE operations share this opaque representation. Native and inlined header operations are outside the contract. |
| `strcpy_s` | `crates/baremetal-hle/src/host_posix/ucrt/string.rs` and helpers `g_cpy_s` and `g_put_s` | Bounded scan, copy with terminator and checked failure paths. Guest errno and invalid-parameter callbacks are pending. |

The public Win32 and CRT signatures come from Microsoft Learn. [SList API](https://learn.microsoft.com/en-us/windows/win32/api/interlockedapi/) · [strcpy_s](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/strcpy-s-wcscpy-s-mbscpy-s-mbscpy-s-l)

**LOCALLY VALIDATED** — The Windows suite passes all 49 tests. The native and lifted synthetic PE both execute the four added imports with equivalent successful results. The raw adapter checks cover alignment, permissions, empty list behavior, return order, copy failure and buffer bounds. Private Windows preparation generated a 10/22 primary and 15/41 dependency plan with two cross-module bindings. The unsigned IPA passed packaging checks. The 25/63 count is a preparation result pending iPhone binding verification. Both real DLLs remain inspection only.

The 38 remaining identities need guest module registration and verified export discovery with loader lifetime rules, FLS teardown with guest callbacks, critical-section ownership and waiters, process and CPU policy, CRT startup and shutdown, and guest exception and unwind state. Additional conversion and formatting imports need guest CRT error state and Win64 variadic argument handling. Start with the shared module registry, including module names, reference counts and valid export tokens. Then exercise the dependent groups in synthetic guests before preparing controlled initialization.

For CI after publication, run **BareMetalVI AOT Subsystem CI** with its default inputs on `feature/complete-system-imports`. Download `MetalCity-generic-unsigned.ipa` from the `windows-ios-toolchain` artifact. Reuse the [paired packaging commands](#package-and-test-the-detailed-report) with a fresh output directory. A previously built generic app with the detailed pair interface can also display the updated framework and will retain its existing app version.

Install the locally repackaged IPA in SideStore. Run **Diagnostics → CPU and System APIs → Verify prepared module imports** twice. Compare both reports against the prepared counts of 10/22 and 15/41, 38 unresolved, zero invalid, 209/209 relocations, 364/364 function mappings, 2/2 cross-module bindings and zero live allocations or handles. Expect status 0 with initialization blocked. Return both complete reports with the app build, device model, iOS version and signer.

## Runtime binding report

The 0.4.11 source retains the same pair ABI and adds a final inspection of every IAT slot before cleanup. It checks each typed token against its registered handler, each directly bound export against the dependency mapping, and each unresolved slot against its original contents. The off-main-thread iPhone report adds the app version and build, framework manifest identity, combined binding duration and cleanup totals.

**LOCALLY VALIDATED** — The latest Windows preparation plans 15/22 primary and 19/41 dependency imports, or 34/63 total. The private baseline counted 38 distinct missing identities. The updated inventory contains 29 of them. The real inputs have 209 DIR64 relocations, 364 function mappings and two planned cross-module bindings. The preparation validates source provenance and produces one ARM64 device framework for both guest images with no framework initializers. Runtime IAT checks and cleanup for these real inputs await the device run.

All 49 Windows tests and the ABI v1/v2/v3 native regression builds passed. The synthetic packaging test accepts the matching report marker and rejects both older app layouts. The callback-walk test uses synthetic dispatch targets to check order, skipped null entries, first-error return and preflight rejection. PowerShell syntax and workflow lint passed. The macOS build and physical iPhone checks are pending.

| Adapter group | Pinned BareMetalVI-iOS source | Scope |
|---|---|---|
| `GetModuleHandleA/W`, `GetModuleFileNameW`, `GetProcAddress` | `crates/baremetal-hle/src/modules/kernel.rs` | Case-independent ASCII DLL lookup, an inspection-owned virtual path, and case-sensitive direct named or ordinal exports. Handles are live image bases and expire when the image is unregistered. There is no guest EXE in the inspection session. Forwarders and dynamic loading are outside this adapter. |
| `IsProcessorFeaturePresent` | `crates/baremetal-hle/src/host_posix/system.rs` and `crates/baremetal-recomp/src/rt_host.c` | The pinned guest feature policy, including its conservative treatment of fast-fail. It does not report host ARM features. |
| `RtlLookupFunctionEntry` | `crates/baremetal-hle/src/host_posix/unwinding.rs` and `crates/baremetal-loader/src/native/seh/dispatch.rs` | Static function lookup in a checked read-only AMD64 exception table. The adapter does not process unwind operations or dynamic function tables. |
| `_initialize_onexit_table`, `_initterm`, `_initterm_e` | `crates/baremetal-hle/src/host_posix/ucrt/runtime.rs` and the recompiler's `rt_call_guest` | On-exit table setup and bounded initializer walks with preflighted lifted targets. The walk skips null entries and returns the first callback error for `_initterm_e`. The real diagnostic supplies no guest stack and calls none of these handlers. |

These adapters use BareMetalVI-iOS revision `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, available in the local checkout. The pinned source URL was unavailable to the web checker. Existing source comparisons and license terms are recorded in the [upstream audit](BAREMETALVI_IOS_AUDIT.md). [Win32 loader API](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/) · [Win64 function lookup](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtllookupfunctionentry) · [CRT initializer tables](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/initterm-initterm-e)

The remaining `LoadLibraryA`, `LoadLibraryExW` and `DisableThreadLibraryCalls` require guest module search and acquisition, reference ownership, and attach and detach notifications. The four FLS imports need thread and fiber lifetime hooks that can deliver teardown callbacks before retiring a context. The four critical-section imports need independently owned guest threads and a tested blocking wakeup mechanism. Exception filters, context capture and unwind require an active Win64 exception dispatcher, caller-context capture, continuation and isolated termination. The remaining CRT calls need environment and argv state, on-exit table registration and execution, per-thread error services and guest variadic argument decoding. Pointer encoding requires a consistent guest process policy across the providers that consume those values. The private inventory retains per-slot details under the ignored build directory.

### Package the consolidated diagnostic

After publication, run **BareMetalVI AOT Subsystem CI** on `feature/complete-system-imports` with default inputs. Download and extract the `windows-ios-toolchain` artifact. The older 0.4.9 (83) generic app displays the previous paired diagnostic and is rejected by the new packaging command. The new framework can be prepared on Windows before receiving the generic build.

```powershell
$Prepared = '.\build\title-inspection\comprehensive-bindings-device'
$Generic = '.\build\generic-runtime-report\MetalCity-generic-unsigned.ipa'
$TestIpa = Join-Path $Prepared 'MetalCity-runtime-bindings-unsigned.ipa'
python .\tools\windows\title_inspection.py package $Generic $Prepared $TestIpa --require-runtime-report
if ($LASTEXITCODE -ne 0) { throw 'Consolidated runtime IPA packaging failed' }
python -m zipfile -t $TestIpa
```

Use the [paired preparation commands](#package-and-test-the-detailed-report) to rebuild the framework from the original DLLs and their matching prior AOT reports. Use a fresh output directory for each prepare run. The signed library digest may differ from the unsigned digest. The ABI and manifest identity must still pass.

Install the resulting IPA through SideStore. From the Home Screen, open **Diagnostics → CPU and System APIs → Verify runtime bindings**. Run it twice without restarting the app. Expect status 0, 15/22 and 19/41 bound, 29 unresolved, zero invalid, 2/2 cross-module targets, 209/209 relocations, 364/364 mapped functions and zero live allocations and handles. Initialization must remain blocked. Return the complete reports with the device, iOS version and signer. Include app and diagnostic identities, registration, relocations, mapping, each import count, cross-module results, cleanup, binding and total durations, footprint and headroom. The project-owned native and lifted behavior tests run separately on Windows.

## Bounded CPU AOT on Windows

### Selected DLL readiness

The local inventory confirms 22 import slots, 17 DIR64 entries, no static TLS directory and 552 bytes of exception-directory data. The decoder found three register jumps without recovered tables.

| Requirement | Synthetic baseline | Remaining title blocker |
| --- | --- | --- |
| 22 import slots | Static resolver and verified ABI v3 call. The upstream diagnostic adds one named cross-module binding and a checked synthetic host callback through `rt_import_bind`. | Resolve each Xbox contract and verify its signature, pointer ownership and semantics. |
| 17 DIR64 entries and image mapping | Two rebased buffers, preferred-base checks and malformed DIR64 cases exercise the probe adapter and `rt_image_add`. | Validate all title fixups and section protections with upstream PE mapping. Multi-block title data and cross-image relocation targets remain unverified. |
| Three indirect register jumps | The probe covers lifted indirect calls, nested dispatch and two unknown target rejections through `rt_dispatch`. | Validate tail jumps and actual target sets. |
| Thread context | Two sequential guest contexts, stack bounds and nested import restoration exercise `rt_thread_init` and `rt_call_guest`. | Validate thread lifetimes and GS expectations. TLS directory absence alone gives no execution guarantee. |
| Initialization and unwind | Synthetic callable export with owned buffers and teardown. Upstream has native attach ordering and an x64 unwind interpreter. | Verify dependencies, initializers, guest exceptions and unwind behavior before title execution. |

The upstream diagnostic framework passes Windows structural inspection. Its runtime cases await signed iPhone execution.

Run from the repository root in an x64 Visual Studio Developer PowerShell with Python, Rust 1.98.1 and Windows LLVM configured. Run the existing inventory first. Use the same game directory and the output directory containing `modules.json` and `dependency-report.json`.

```powershell
$env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
python .\tools\windows\title_aot.py --game-directory 'E:\XboxGames\MyGame' --inventory .\build\title-dependencies
```

Use `--module` to select an eligible relative path already in the graph and `--sdk-root` for a locally authorized iPhoneOS SDK. The automated ranking first checks the PE, image and executable sizes, then prefers fewer initialization requirements, less code and fewer unresolved imports. It also records unwind entries, exports, dependency depth and relocations. The default experiment deadline is 120 seconds after the pinned recompiler is prepared. The tool analyzes all functions upstream discovers in the selected image, with an 8 MiB PE and virtual image limit, 256 KiB executable section limit and 2,048 function limit.

Each run writes a private `build/title-aot/<run-id>/report.json`. Schema 1 records the selection, candidate ranks, import resolver results, upstream pin and compiler digest, stage status and per-command timings. Windows provides a peak working set for each child process when available. Coverage measures the pinned lowering implementation on its discovered function groups. The separate `analyze` report measures the narrower `.pdata` range set, including indirect calls, jump tables, SIMD, RIP-relative findings and relocation targets. Heuristic function discovery and decoded ranges can miss reachable code or include padding. The stage logs preserve unsupported forms, static checks and compiler diagnostics. The inspection stage publishes the unsigned local `analysis.dylib` after the ARM64 iPhoneOS Mach-O checks pass. Generated C, the temporary original PE snapshot, and object files are removed after the attempt. Keep the report, logs and dylib local.

### Windows result

The smallest eligible dependency had 5 KiB of file-backed executable section data, a 32 KiB virtual image, 22 regular import slots across nine libraries, 17 DIR64 entries, no static TLS directory and 46 unwind table entries. Its size, absence of TLS and relatively small import surface make it suitable for a first experiment. It contains CPU feature detection, system import thunks and guest unwind metadata. This sample provides limited coverage of graphics, wide SIMD and main executable behavior.

- **Decoded.** The upstream `.pdata` scan decoded 1,125 instructions with zero decode failures across its 46 entries. It found 26 indirect calls, three register jumps without recovered tables, and no recovered jump tables. It recorded SSE2 and CPUID/XGETBV forms, plus a GS-relative instruction that still requires guest thread state. The remaining executable bytes include code outside `.pdata`, padding or regions with uncertain boundaries.
- **Lifted.** Upstream discovered and lowered 60 functions, with zero stubbed functions in the strict lift and no hard static findings. Discovery took about 25 ms and lifting about 20 ms on Windows. The source and headers totaled 248,786 bytes.
- **Compiled and linked.** LLVM 21.1.8 compiled 66,464 bytes of ARM64 objects in about 1.31 seconds. The link stage took 0.13 seconds including native symbol inspection and interface generation. The 104,264-byte unsigned dylib passed the iPhoneOS Mach-O checks. The largest observed Windows child working set was about 84 MiB. These host measurements provide no iPhone memory estimate.
- **Runtime verification pending.** Three imports have local export candidates, 18 have unverified API-set mappings, and one matches the Windows clock contract with an unverified Xbox mapping. Base relocation, guest initialization, GS-backed thread state, indirect target resolution and exception behavior all require runtime evidence. The SDK-free link uses an explicit native symbol allowlist and upstream's `libSystem` link interface generator. Native symbol availability on iOS, guest IAT bindings and the DLL entry point remain untested.

### Reuse and runtime integration

| Reference | Source evidence and decision |
| --- | --- |
| BareMetalVI-iOS `e704259a1e9da89fb20d0daf8e182c8268bab8b3` | `crates/baremetal-recomp/src/main.rs` exposes the analysis and strict lift commands. `discover.rs`, `analyze.rs::decode_function`, `lib.rs::groups` and `lift.rs::lift_function` handle discovery, decode and lowering. `tools/lift-win/lift_win.py` supplies the compilation pattern. The tool uses the upstream CLI directly, its iOS sysroot and `tools/ios/link_stubs.py`. The top-level lift script also handles game-specific input preparation and packaging through `tools/ios/build_ipa.py`. Those steps stay outside the probe. The public fork's HEAD matched the existing compiler pin during inspection. |
| BareMetalVI `ff6270bf0fa87d348f9fb6dd11867b2ffcd73832` | `crates/baremetal-recomp/src/main.rs` exposes the same strict split lift pattern. `docs/architecture.md` and `tools/macos/lift-all.sh` describe the original macOS route and its loader/HLE boundary. The original source listing includes the same loader and HLE module families. The iOS pin supplies the Windows compile and iOS adaptation already used here. |
| VIvid `5957122b9de041a0927707b840c85ecb964f6afd` | `docs/architecture.md` describes its macOS native loader and HLE dispatch. The source listing locates initialization in `crates/victory-loader/src/native/run.rs`, guest thread state in `native/teb.rs` and homegrown system calls in `crates/victory-hle/src/modules/xgameruntime.rs`. Its architecture is a reference for dispatch and initialization. This experiment takes no dependency on its host or AOT claims. |
| MetalVI `42b134f6d86d79fe8b54ef1f4dc44125ad713ec6` | `README.md` describes the Rosetta macOS path and points to `native/victorymetal/build.sh` for Metal converter linkage. This is a graphics reference. MetalCity retains on-device shader conversion and external asset streaming. |
| LARP `8e9044a022072158ce0f7ff0b7ecd2151727cf10` | `crates/larp-loader/src/tls.rs` documents the Windows PE TLS index and GS lookup assumptions. `apps/larp/src/native/run.rs` and `crates/larp-hle/src/modules/xgameruntime.rs` locate Windows initialization and system library code. Any alias or API reuse needs an explicit iOS ABI and semantic check. |
| XCL and Utsuro | GitHub returned 451 for XCL, so the current sources and revision could not be inspected. Utsuro `635721fe00580f668d12bd0cbeb273f1a82e4d12` describes Xbox One support in `README.md` and remains a future platform reference. |
| Microsoft | Public GDK `8da27a405c743408462c4208796e03e743540208` and Xbox GDK Samples `b1e77b6ac10f95b07296025fda171ca2ddc42dbe` document public developer interfaces. The PE/COFF, Win64 and x64 unwind documentation guide relocation, calling convention and exception work. Xbox API-set bindings need independent verification. |

References: [BareMetalVI-iOS](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [BareMetalVI](https://github.com/BareMetalVI/BareMetalVI/tree/ff6270bf0fa87d348f9fb6dd11867b2ffcd73832) · [VIvid](https://github.com/Deya012/VIvid/tree/5957122b9de041a0927707b840c85ecb964f6afd) · [MetalVI](https://github.com/Aoody743/MetalVI/tree/42b134f6d86d79fe8b54ef1f4dc44125ad713ec6) · [LARP](https://github.com/larp-more-better/larp-more-better/tree/8e9044a022072158ce0f7ff0b7ecd2151727cf10) · [Utsuro](https://github.com/Leviidev/Utsuro/tree/635721fe00580f668d12bd0cbeb273f1a82e4d12) · [GDK](https://github.com/microsoft/GDK/tree/8da27a405c743408462c4208796e03e743540208) · [Samples](https://github.com/microsoft/Xbox-GDK-Samples/tree/b1e77b6ac10f95b07296025fda171ca2ddc42dbe) · [PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) · [Win64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention) · [x64 unwind](https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64)

Start with `crates/baremetal-rt/src/lib.rs::{attach_unit, import_thunk, thread_init}` and `crates/baremetal-recomp/src/rt_host.c::{rt_image_add, rt_import_bind, rt_dispatch}` against a synthetic guest. Reuse MetalCity's ABI v3 relocation, registration and typed rejection cases, and keep storage behind its existing file and handle services. Evaluate `NativeImage::{map_file, export_symbol, tls, write_slots}` from `crates/baremetal-loader/src/native/image.rs` alongside the existing guest mapping and static resolver. Review `native/run.rs` for attach ordering, `native/teb.rs::register_tls` for per-thread initialization and `native/seh/unwind.rs::virtual_unwind` for later exception tests. `apps/baremetal-ios/src/boot.rs::run` shows how the fork wires these pieces together. Upstream `baremetal-hle/src/host_posix/ucrt/runtime.rs::_initterm` and `modules/xgameruntime.rs` provide targeted API sources. Bind and validate only the services a synthetic initialization case needs before considering a signed title diagnostic.

The experiment runs upstream tooling and compiles its emitted runtime from the GPL-3.0-or-later checkout without vendoring source. Preserve existing GPL notices and review any additional code and dependencies before distribution. The new synthetic test runs in the existing **BareMetalVI AOT Subsystem CI** Windows job. It validates a complete lift and structural link and verifies that an unsupported synthetic instruction prevents compilation.

## Final system import integration

**DEVICE VERIFIED** — The previous framework passed both iPhone 17 runs with 15/22 primary and 19/41 dependency imports bound. Both runs reported 2/2 cross-module bindings, 209/209 relocations, 364/364 function mappings, zero invalid bindings and zero live allocations or handles. The highest reported footprint was 34.7 MB, the minimum headroom was 3.26 GB and initialization remained blocked.

**DEVICE VERIFIED** — App 0.4.11 (88) on iPhone 17, iOS 27.3, signed through SideStore, reported 17/22 primary and 28/41 dependency bindings twice. Both runs reported 18 unresolved imports, zero invalid bindings, 209 DIR64 relocations, 364 function mappings, two direct cross-module bindings and zero live allocations or handles after cleanup. The maximum reported footprint was 40 MB and the minimum sampled process headroom was 3.26 GB. The diagnostics took 32.361 ms and 4.147 ms. No guest initializer ran.

### DLL initialization readiness

**DEVICE VERIFIED** — The readiness diagnostic reported **46/63 bindings** twice with 17/22 primary, 29/41 dependency, 17 unresolved and zero invalid. The second run identifies app 0.4.12 (89) with the updated inspection framework. Both runs passed cross-module binding and cleanup, reported dependency-first attach order and left both initializers unexecuted. The diagnostic took 31.760 ms and 4.066 ms. The highest reported footprint was 37.7 MB and the minimum sampled process headroom was 3.26 GB.

The additional binding is the exact CRT `atol` contract. The adapter uses the pinned `host_posix/ucrt/convert.rs::parse_int` signed 32-bit behavior, checks guest reads and keeps CRT errno in the guest context. Synthetic tests match native Windows UCRT for decimal prefixes and overflow. The adapter uses the C locale and limits reads to 64 KiB. A guest `_errno` accessor and invalid-parameter callbacks remain pending.

**DEVICE VERIFIED** — The 48/63 framework passed twice on the base iPhone 17, iOS 27.3, using LiveContainer. App build 0.4.12 (89) reported 18/22 primary and 30/41 dependency, 15 unresolved, zero invalid, cross-module binding PASS and zero live allocations or handles. Both initializers remained unexecuted. Diagnostics took 30.788 ms and 4.181 ms. Maximum reported footprint was 41.4 MB and minimum sampled process headroom was 5.96 GB. The signing configuration and effective entitlements were not independently inspected.

The Windows preparation checked both PE entry points against the registered executable dispatch table, preserving 209 DIR64 relocations, 364 mapped functions and two cross-module bindings. The readiness package uses the compatible 0.4.12 UI.

### Signing and memory budgets

Some sideloading workflows can omit `com.apple.developer.kernel.increased-memory-limit` from the final signature or profile. If the capability is missing, try another signing workflow that preserves it or follow the iRAM-Plus instructions for Apple Account signing. For LiveContainer, check the host instance that runs MetalCity. [iOS memory signing and troubleshooting](IOS_MEMORY_SIGNING.md#if-the-entitlement-is-missing)

Before a game launch or large memory test, show the measured process headroom and current footprint in the launcher. Warn when the measured budget cannot accommodate the planned allocations and reserve. Budget against live available memory and Metal capabilities, and recheck during streaming. Record the signer and container configuration with device results. The 5.96 GB sample is an observation from this LiveContainer run, and the earlier 3.26 GB SideStore sample came from a different run. The effective entitlement and cause of the difference remain unverified. A provisioning check and comparable workload measurements can establish the signing effect.

- `RtlCaptureContext` follows `crates/baremetal-hle/src/title.rs::arm64::{context_of,capture_context}` and `crates/baremetal-loader/src/native/seh/context.rs::Context` at the pinned iOS revision. It writes the lifted guest registers, checked return PC and post-return stack pointer into an aligned AMD64 context. The same synthetic guest verifies RIP, RSP, RBX and XMM1 on native Windows and after lifting. Default flags, segments and MXCSR follow the upstream guest model. This adapter does not unwind or restore a context. [Microsoft capture contract](https://learn.microsoft.com/windows/win32/api/winnt/nf-winnt-rtlcapturecontext)
- `_initialize_narrow_environment` follows `crates/baremetal-hle/src/host_posix/ucrt/runtime.rs::environment`. The process starts with an explicitly empty guest environment and keeps its initial vector separate from the current environment pointer. Companion accessors share this storage and are not present in the two inspected DLLs. Tests check lazy setup, repeat initialization, pointer replacement, inactive-context rejection and reset. The app environment is never copied into the guest. [Microsoft CRT environment](https://learn.microsoft.com/en-us/cpp/c-runtime-library/environ-wenviron?view=msvc-170)
- The synthetic attach sequence follows `native/run.rs::attach_dll` and `run_entry_with_qos`. The host calls a project-owned lifted fixture with Win64 attach arguments and checks the incoming alignment and shadow space. The harness covers dependency-first order, reverse detach, duplicate and reentrant requests, and rollback when the primary attach returns false. It uses two logical module positions around the lifted fixture. Real calls still require a verified execution boundary.

The 15 remaining slots each have a distinct import identity. The pending groups are guest thread notification delivery for `DisableThreadLibraryCalls`, command-line and CRT termination state for `_configure_narrow_argv` and `_cexit`, Win64 variadic and format semantics for `__stdio_common_vsprintf_s`, a guest-only termination boundary for `abort`, `terminate` and `TerminateProcess`, and the corresponding exception delivery, continuation and unwind paths for the remaining filter and unwind APIs. `EncodePointer` remains unresolved pending a compatible process-scoped runtime policy. The inspection path invokes neither real initializer.

### Controlled initialization and launcher budget

The first Windows build in this milestone prepared **49/63 bindings**, with 19/22 primary and 30/41 dependency. It preserved 209 relocations, 364 function mappings and both cross-module entries. The dependency graph gives dependency → primary, with both entry points present in the lifted registry.

The new `_configure_narrow_argv` provider adapts the process-owned argument state in the pinned BareMetalVI-iOS `crates/baremetal-hle/src/host_posix/ucrt/runtime.rs`. This isolated DLL session supplies one literal guest program name and no other arguments. Both argument modes use that vector since the configured command line has no wildcard operands. The implementation preserves existing values in no-arguments mode, validates the mode and provides session-owned argument accessors. Tests cover initialization, invalid modes and reset. The guest receives no host command line. [Microsoft CRT argument globals](https://learn.microsoft.com/en-us/cpp/c-runtime-library/argc-argv-wargv)

The Windows synthetic runner executes the lifted fixture in a disposable subprocess. The tests verify a timeout on a loop inside a lifted function, confirm that an invalid dispatch traps inside its own subprocess, and check attach order, reentry and reverse rollback on normal return. The pinned lifter emits native branches for its loops, and `rt_host.c` does not provide a cooperative budget that covers these paths. Its default trap can terminate the hosting process. The Windows test deadline is a subprocess boundary. Real iPhone execution still needs checked guest stack and thread state, recoverable import and dispatch failure propagation, cooperative checks inside native loops and the remaining system services. No real initializer was attempted.

The 14 unresolved slots still need thread notifications, CRT shutdown and variadic formatting, guest-only termination, exception delivery and unwind, and a compatible process-scoped pointer policy. LiveContainer and standalone SideStore results should record separate process headroom and launch conditions. See the [launcher memory budget and signing notes](IOS_MEMORY_SIGNING.md#launcher-memory-budget).

### Paired runtime subsystem integration

The [full-title batch tool](FULL_TITLE_AOT.md) builds a wider private module set and reports its static dependency graph independently of the paired diagnostic below.

The Windows builds prepared 50/63 after module notification policy, 51/63 after CRT exit cleanup, 52/63 after process pointer state, and **54/63** after direct exception-filter dispatch.

**DEVICE VERIFIED** — App 0.4.15 (92) reported **54/63 bindings** on both runs, with nine unresolved slots, zero invalid bindings, 2/2 cross-module bindings and zero live allocations or handles after cleanup. The detailed run reported 21/22 primary and 33/41 dependency bindings, 209/209 DIR64 relocations and 364/364 function mappings. The diagnostic build identity matched the combined IPA. Reported run times were 29.678 ms and 4.205 ms. The highest sampled footprint was 38.5 MB and the minimum sampled process headroom was 5.96 GB. The log did not state the signing method. Both initializers remained unexecuted, and the attach plan remained dependency first.

**DEVICE VERIFIED** — Build 0.4.16 (93) ran all eight synthetic execution-boundary cases successfully on iPhone 17, then reported 54/63 real bindings with 5.96 GB sampled headroom. Private Windows preparation reproduced that binding plan. The dependency order is VCRuntime followed by the FidelityFX loader. Both real initializers remain blocked. [Controlled initialization and remaining prerequisites](CONTROLLED_DLL_INITIALIZATION.md)

**DEVICE VERIFIED** — Build 0.4.18 (95) passed headers for the 16 prepared title modules and the shared runtime on iPhone 17. The same build reconfirmed 54/63 real bindings, 2/2 cross-module bindings, 8/8 synthetic execution cases and clean teardown, with 5.95 GiB of process headroom in the paired run. Both real initializers remained blocked. The header-check log did not include SSD file hash results.

**DEVICE VERIFIED** — Build 0.4.20 (97) passed 9/9 synthetic cases, including cross-module trap recovery. It reported 54/63 real bindings, 2/2 cross-module bindings, clean teardown and 5.95 GiB headroom. Both real initializers were blocked.

**DEVICE VERIFIED** — The 0.4.21 iPhone run verified 22/22 FidelityFX and 38/41 VCRuntime slots, 2/2 cross-module bindings, the synthetic runtime adapters and 9/9 execution boundary cases. Both real initializers were blocked.

**LOCALLY VALIDATED** — The 0.4.22 Windows runtime verified 63/63 bindings. `RaiseException`, `RtlUnwind` and `RtlUnwindEx` use the checked frame walker and the pinned continuation mechanism. Native Windows passed the five-call reference sequence. The lifted runtime passed all 11 cases twice, including nested dispatch, landing-pad continuation, invalid input and recovery from an exhausted execution budget. The 0.4.22 iPhone 17 run subsequently verified 63/63 bindings and 11/11 lifted exception cases.

**LOCALLY VALIDATED** — Windows linked and packaged all 18 inventoried modules. The full-title package retains the static dependency graph and unsigned library identities. Full-title runtime registration, dynamic imports, DLL attach and main entry execution remain pending. [Full-title preparation](FULL_TITLE_AOT.md)

| Dependency order | Integrated behavior and limits |
| --- | --- |
| Image registration and thread state | The per-image policy follows BareMetalVI-iOS `native/run.rs::disable_thread_calls`. It accepts a registered DLL handle, rejects static TLS and leaves process notifications enabled. The synthetic lifecycle checks that the opt-out survives repeated calls and is cleared by registry teardown. The prepared pair has no static TLS directory. Guest thread creation, PE TLS initialization, and FLS thread-exit callbacks remain outside the inspection session. |
| Guest CRT lifetime | The process exit list follows `host_posix/ucrt/runtime.rs::AT_EXIT` and `run_handlers`. `_cexit` drains registered callbacks in reverse order, including callbacks added during cleanup, and returns to the guest. The process currently has no guest CRT stream handles. The DLL-local on-exit table remains separate. |
| Guest process pointer state | `EncodePointer` and `DecodePointer` share a per-session OS-generated cookie. The synthetic lifted guest and native Win64 fixture both check that the pair returns the original pointer. The pinned upstream pair returns its input unchanged. |
| Direct exception-filter dispatch | The process owns the top-level filter and can replace or clear it. An explicit `UnhandledExceptionFilter` call validates the guest exception/context records, dispatches the registered target and returns its disposition. Synthetic checks cover invalid records, handler replacement, recursion and context edits. Automatic SEH delivery and context restore remain gated. |

The private unwind audit found 46 primary runtime functions with ten chained unwind records and 236 dependency runtime functions with two version-2 records. All five distinct language-handler addresses appear in the lifted registry. The 0.4.22 software exception tests exercise synthetic handlers and restoration. Real title handlers and delivery from native faults remain unverified.

| Bound imports | Verified scope and remaining limits |
| --- | --- |
| `TerminateProcess`, `abort`, `terminate` | The synthetic supervisor recovers guest termination. Real lifetime and synchronization cleanup remains to be verified. |
| `__stdio_common_vsprintf_s` | The pinned formatter checks Win64 argument and output ranges with default C locale and no guest invalid-parameter callbacks. |
| `RtlVirtualUnwind` | The checked walker validates guest stack memory and Win64 output records. Chained and version-2 formats are exercised locally. The optional nonvolatile context-pointer array must be null. |
| `RaiseException`, `RtlUnwind`, `RtlUnwindEx`, `_seh_filter_dll` | The paired runtime binds all four slots. Synthetic Windows tests exercise the supported dispatcher and unwind semantics. C++ unwind consolidation, collided unwind and execution of the title's own handlers still need validation or implementation. |

The newer [BareMetalVI revision](https://github.com/BareMetalVI/BareMetalVI/tree/61a69be45fc45985b9d40f1ea3abcac7c7cfa174) has identical frame-walker and CRT formatter sources. Its fatal exception path still exits or aborts the host. [VIvid](https://github.com/Deya012/VIvid/tree/5957122b9de041a0927707b840c85ecb964f6afd) supplies another loader dispatch reference. [LARP](https://github.com/larp-more-better/larp-more-better/tree/8e9044a022072158ce0f7ff0b7ecd2151727cf10) handles guest TLS on a native Windows execution path. These comparisons leave the iOS dependency pinned.

Use the 0.4.23 generic IPA from **BareMetalVI AOT Subsystem CI** and follow the combined procedure. The paired preparation instruments guest memory operations in the pinned lifted units and checks CRT rollback with a synthetic guest. Windows ran both actual entry points successfully, with VCRuntime first, and verified reverse detach and resource release. Full-title startup requires title-wide live binding, guarded modules, and broader TLS, threading and graphics support. [Combined iPhone test and packaging](CONTROLLED_DLL_INITIALIZATION.md)

The private AOT records show that both PE entry points were lifted and the dependency precedes the primary DLL. Neither reports static TLS or delay imports. Both carry exception metadata. The planning step uses normal PE imports to reject dependency cycles and records entry RVAs only in the private report. Static metadata does not establish that the CRT, guest thread state or unwind paths are ready.

At pinned BareMetalVI-iOS revision `e704259a1e9da89fb20d0daf8e182c8268bab8b3`, `crates/baremetal-loader/src/native/run.rs` implements TLS notifications and dependency-first process attach in `run_entry_with_qos`. It detaches already attached DLLs in reverse order when an attach returns false. `crates/baremetal-recomp/src/rt_host.c` implements `rt_thread_init` and `rt_call_guest`, including Win64 stack and argument setup. MetalCity uses the existing RT_MULTI mapping and binding diagnostic for preflight. The upstream `rt_trap` calls `abort` and the inspected execution path provides no verified cooperative bound for a lifted initializer. The first execution attempt remains blocked by this limitation, 18 unresolved imports, and missing validation of guest stack, CRT lifecycle and failure recovery for attach.

In the updated app, open **Diagnostics → CPU and System APIs → Check DLL initialization readiness**. This checks both paired images and reports the attach plan and blockers. **Verify runtime bindings** remains available. For packaging, use a fresh paired build and a generic IPA from **BareMetalVI AOT Subsystem CI** on the initialization branch. Download `MetalCity-generic-unsigned.ipa` from the `windows-ios-toolchain` artifact and pass `--require-initialization-report` to `title_inspection.py package`. Install the separate output through SideStore and send both complete runs, including app build, diagnostic identity, binding and cleanup results, attach order, blocker messages, memory and elapsed time.

| Group | Reused BareMetalVI-iOS implementation | Scope |
|---|---|---|
| `LoadLibraryA`, `LoadLibraryExW` | `crates/baremetal-hle/src/modules/kernel.rs` | Retains a prepared guest module by its name in the live RT_MULTI registry. References last for the inspection session. New image loading and nonzero flags remain unsupported. |
| `FlsAlloc`, `FlsFree`, `FlsGetValue`, `FlsSetValue` | `crates/baremetal-hle/src/host_posix/system.rs` | Shared slots and values isolated by registered guest TEB. Explicit free clears values before dispatching checked lifted callbacks. Automatic thread or fiber exit callbacks still need a lifecycle hook. |
| Four critical-section imports | `crates/baremetal-hle/src/host_posix/sync.rs::Cs` and its critical-section handlers | Reuses the guest layout and recursive ownership model. The iOS backend blocks on a host pthread mutex. The Windows test exercises ownership and contention with two host threads using a test lock backend. |
| `_execute_onexit_table` | `crates/baremetal-hle/src/host_posix/ucrt/runtime.rs::_execute_onexit_table` | Validates the session-owned callback allocation, calls lifted callbacks in reverse order and releases the allocation. Reentrant mutations of the exit table are rejected. |

The upstream source is pinned at `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. Attribution and source comparisons are recorded in the upstream audit. [BareMetalVI-iOS audit](BAREMETALVI_IOS_AUDIT.md) · [Microsoft FLS cleanup](https://learn.microsoft.com/en-us/windows/win32/api/fibersapi/nf-fibersapi-flsfree) · [Microsoft critical sections](https://learn.microsoft.com/en-us/windows/win32/sync/critical-section-objects)

The 18 remaining identities require coordinated runtime work. `DisableThreadLibraryCalls` needs guest attach and detach notifications to suppress. The exception filters, context capture and unwind APIs need a Win64 exception dispatcher with caller state and continuations. Termination and abort paths need an isolated guest-process exit boundary. The remaining CRT calls need environment and argv ownership, process exit handlers, per-thread error storage and Win64 variadic formatting. `EncodePointer` needs a coherent guest process pointer policy. The per-slot inventory stays under the ignored build directory.

All 49 Python and Windows fixture tests passed, including synthetic FLS isolation and callbacks, reverse exit callback order and release, and concurrent critical-section recursion. ABI v1/v2/v3 native regression builds passed. PowerShell syntax, workflow lint and static framework checks passed. The iOS simulator and physical device checks are pending.

The new device diagnostic requires a generic IPA containing the consolidated runtime binding report. After publishing `feature/final-system-imports`, dispatch **BareMetalVI AOT Subsystem CI** with default inputs. Extract the `windows-ios-toolchain` artifact to `build/generic-runtime-report`.

```powershell
$Prepared = '.\build\title-inspection\final-paired-device'
$Generic = '.\build\generic-runtime-report\MetalCity-generic-unsigned.ipa'
$TestIpa = Join-Path $Prepared 'MetalCity-final-runtime-bindings-unsigned.ipa'
python .\tools\windows\title_inspection.py package $Generic $Prepared $TestIpa --require-runtime-report
if ($LASTEXITCODE -ne 0) { throw 'Final runtime IPA packaging failed' }
python -m zipfile -t $TestIpa
```

Install through SideStore. Run **Diagnostics → CPU and System APIs → Verify runtime bindings** twice in the same app session. Expect 17/22 and 28/41 bound, 18 unresolved, zero invalid bindings, 2/2 cross-module targets, 209/209 relocations, 364/364 function mappings, and zero live allocations and handles. Initialization must remain blocked. Return both complete reports, including ABI, build and framework identity, timing, footprint and headroom, plus the device model, iOS version and signer.
