# BareMetalVI AOT fixture on iOS

For multiple title modules linked against one RT_MULTI library, see [Full-title AOT preparation](FULL_TITLE_AOT.md).

The [paired title inspection guide](REAL_TITLE_COMPATIBILITY.md#hle-integration) covers private two-image linking, separate iPhone reports, and bounded CRT and HLE provider tests. It uses the pinned RT_MULTI registry directly and preserves the existing synthetic ABI v1/v2/v3 paths.

The [shared system services milestone](REAL_TITLE_COMPATIBILITY.md#shared-system-services) extends the same synthetic PE and paired packaging procedure. The native and lifted guests exercise identical list operations and string copy calls.

The [runtime binding report](REAL_TITLE_COMPATIBILITY.md#runtime-binding-report) adds a final check of every IAT slot after both images have been bound. One signed framework contains two guest image descriptors in the existing RT_MULTI registry. The real-title entry point registers, verifies and releases both guest mappings without dispatching their code.

The [latest round](REAL_TITLE_COMPATIBILITY.md#final-system-import-integration) reuses the RT_MULTI registry and its checked callback dispatch for the new FLS and CRT handlers. Verification of real imports still uses the inspection-only entry point.

The [controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md) uses the pinned lift with Clang basic-block instrumentation and a synthetic C supervisor. Windows and iPhone 17 passed the eight synthetic cases. Windows also checks AMD64 context restoration with the pinned frame walker and tests attach sequencing when the supervisor stops a guest.

The prepared launcher reuses the short Guest SSD fixture as its first synthetic title. The same pinned recompiler and runtime run behind Game Library validation and external folder association. [Prepared launch and acceptance test](PREPARED_GAME_RUNTIME.md)

On launcher builds, open **Diagnostics → CPU and System APIs** for the AOT tests. [Launcher guide](LAUNCHER.md)

The local title experiment reuses this compiler pin, the Windows toolchain lookup and the Mach-O inspector. Its `RT_MULTI` host and `rt_unit` export follow upstream's runtime contract. The experimental dylib stays outside the ABI v1–v3 fixture packagers. [Bounded CPU AOT](REAL_TITLE_COMPATIBILITY.md#bounded-cpu-aot-on-windows)

## Upstream runtime diagnostic

The supplied iPhone log confirms repeated ABI 1 sessions with two images, two DIR64 fixups, two imports, native-matching outputs 167 and 177, and zero remaining allocations or handles. Both repeat launches reported approximately 0.10 ms of runtime execution and 3.26 GB of process headroom. The real-title diagnostic reuses the pinned host for function lookup and writes verified import tokens into a disposable image. [Controlled title inspection](REAL_TITLE_COMPATIBILITY.md#controlled-title-inspection)

The title system providers adapt `crates/baremetal-hle/src/host_posix.rs::QueryPerformanceCounter` and `GetCurrentProcessId`, plus `host_posix/system.rs::GetSystemTimeAsFileTime` from the same pinned revision. MetalCity checks guest output addresses before invoking a host clock and uses the existing raw Win64 register interface. Windows exercises the shared C callbacks with controlled inputs and a synthetic PE test compiles all provider kinds into the title framework.

Run **BareMetalVI AOT Subsystem CI** on `feature/upstream-runtime-integration` after pushing it. The Windows job generates the ABI v3 synthetic EXE and DLL, checks native Windows outputs of 167 and 177, and links a separate ARM64 framework using the pinned `rt_host.c`. The `upstream-runtime-windows-evidence` artifact contains the framework, manifest and logs. A dependent packaging job pairs it with the generic app from the same run and publishes `upstream-runtime-unsigned-ipa`.

1. Download `MetalCity-upstream-runtime-unsigned.ipa` and sign the nested framework and app using the existing sideload procedure. [Build and installation guide](BUILDING.md)
2. Open **Diagnostics → CPU and System APIs → Run upstream runtime test** on the iPhone. The test runs off the UI thread and executes two complete sessions.
3. Expect framework load, ABI 1, two registered images at separate ranges, two DIR64 fixups, two bindings, native-matching guest outputs 167 and 177, status 0 on both runs, and zero remaining allocations or guest handles.
4. Return the framework-load line, both run summaries, all check lines, output and cleanup lines, elapsed time, memory footprint and process headroom. Include the iPhone model, OS version and signing method.

The probe projects PE RVAs into two non-executable backing buffers as required by the pinned host's direct-load model. Its synthetic callback checks a Win64 integer and pointer signature through upstream's raw Cpu callback API. It tests two guest contexts on one host thread and a nested guest callback. Separate host threads, PE TLS callbacks, indirect tail jumps, general exception unwinding and title initialization are pending. The diagnostic serializes its sessions and clears its private upstream tables when each session returns.

The guest SSD fixture uses the same pinned recompiler and checked import dispatch to run a separate PE with a typed file import. It preserves ABI v1, v2 and v3 and ships as a separate unsigned framework for local packaging. [Guest file I/O ABI and acceptance test](GUEST_FILE_IO.md)

## Status

**WINDOWS VERIFIED** — On Windows x64, LLVM 21.1.8 built a real AMD64 PE32+ DLL from the checked-in assembly. BareMetalVI lifted both discovered functions with zero stubs. The emitted C compiled into a 49,848-byte iOS 17 ARM64 Mach-O dylib. On Windows, 134 cases matched across the original x86-64 PE, a Windows build of the same lifted C, and an independent arithmetic reference. The lifter rejected malformed PE input and explicitly rejected `RDMSR`.

**DEVICE VERIFIED — ABI v1.** On the base iPhone 17 running iOS 27.3, the signed framework loaded and all six cases matched, including unsigned wraparound and the 32-iteration loop. The original PE hash and the unsigned ARM64 hash matched the Windows artifacts. The diagnostic took 19.974 ms, including 16.477 ms for library loading and 0.012 ms for six calls. Footprint was 26 MB and process headroom was 3.27 GB before and after the test. The [previous C toolchain proof](WINDOWS_AOT_TOOLCHAIN.md) passed 5/5 and the [shader-cache proof](APPLE_METAL_CONVERTER.md#persistent-library-cache) remains verified for its synthetic fixture.

**WINDOWS VERIFIED — ABI v2.** The pinned lifter emitted all three functions with zero stubs. The runtime matched 24 original PE calls and passed four dispatch and import rejections, seven relocation checks, and invalid-argument tests. The local packager reported a 66,728-byte unsigned ARM64 framework executable for iOS 17. The local and CI manifests agree on the guest PE, generated source and unsigned framework hashes.

**CI VERIFIED — ABI v2.** Windows passed 28 recompiler tests and 18 Python tests. The macOS job passed 22 simulator tests, built the generic app for iOS ARM64, and published the unsigned generic IPA.

**DEVICE VERIFIED — ABI v2.** The iPhone loaded the signed 72,080-byte framework, resolved both exports, and passed all eight cases. The embedded original PE and unsigned ARM64 hashes matched the Windows manifest. Three DIR64 fixups mapped a 24,576-byte image at a delta of −1,921,367,856 bytes. The relocated read returned 48, indirect calls returned 67 and 151, and the typed import received 48 and returned 257 before the recompiled guest continued to output 427. Both invalid targets, the missing import, and the unsupported signature returned their expected statuses. Library load took 16.125 ms, runtime execution 0.119 ms, and the full diagnostic 19.570 ms. The two footprint samples were 25.4 MB and both process headroom samples were 3.27 GB.

## Pin and source audit

The CPU recompiler is pinned to BareMetalVI-iOS `e704259a1e9da89fb20d0daf8e182c8268bab8b3`. Its merge base is the independently pinned shader revision `36930a80903423245552408fea77ebf63c233739`. The two compilers have separate APIs and entry points. The existing shader pin continues to build the linked Rust shader library. No upstream files needed modification. [Pinned iOS fork](https://github.com/Zapre/BareMetalVI-iOS/tree/e704259a1e9da89fb20d0daf8e182c8268bab8b3) · [Existing upstream audit](BAREMETALVI_IOS_AUDIT.md)

| Area | Pinned source and behavior |
|---|---|
| Input and discovery | `crates/baremetal-recomp/src/image.rs::Image::parse` reads PE images using the `baremetal-pe` format layer. `discover.rs::discover_with` seeds functions from PE entry points, exports, unwind ranges, TLS callbacks and DIR64 relocation targets, and scans reachable control flow with iced-x86. This fixture uses an exported entry, a direct call and unwind records. ELF, Mach-O guest input and executable containers outside this PE path are outside this proof. |
| Strict lifting | `src/main.rs` implements `lift-split`. It runs `lib.rs::check_image` and then `lift_image_split`. We pass no allowlist. It writes one generated `tu_*.c`, `table.c`, `rt.h`, `rt_unit.c` and an unused `rt_host.c`. `lift.rs::lift_part` and `lift_function` translate operands, registers and lazy flags into C. Windows Clang then produces Mach-O objects, and `ld64.lld` links the iOS dylib. |
| CPU and SIMD coverage | `lift.rs` handles many integer, memory, branch and call forms. Its SSE lowering includes `Addps` and `Movdqu`, and the runtime header defines low XMM and upper YMM state. This fixture exercises 32-bit register writes and zero extension, unsigned wraparound, `ADD/SUB/XOR/TEST`, `JE/JNE`, `LEA`, stack `MOV`, `CALL` and `RET`. SIMD is outside this test. Unknown forms produce lift errors, and trap-producing forms do not establish support. The negative `RDMSR` build must exit unsuccessfully with an explicit instruction diagnostic. |
| Runtime ABI and addresses | `rt.h::Cpu` holds 16 integer registers, vector halves, GS base and fault RIP. `RtFn` is `void (Cpu *)`. `rt_unit.c` exposes the table and image base. `H(va)` converts an image-relative guest VA into a host pointer. The fixture reserves a 16 KiB zero-initialized address anchor for those address calculations and uses a separate 512-byte stack. The lifter performs stack loads/stores through the upstream helpers. The fixture PE has no data imports, TLS, or base relocations. |
| Calls and imports | ABI v1 makes one direct C call to the lifted helper. Full `rt_host.c::rt_dispatch` uses the image table for guest indirect calls and routes IAT thunk addresses to import handlers created by `rt_import_bind`. Its `import_call` marshals Win64 registers to the host ABI and consumes the guest return slot. `crates/baremetal-rt/src/lib.rs::attach_unit` matches the generated image identity. `crates/baremetal-loader/src/native/image.rs::NativeImage::relocate` applies PE base relocations. ABI v2 implements bounded versions of the lookup, thunk, and relocation behavior for this fixture. |
| TLS, faults and memory | Full `rt_host.c` tracks guest threads, per-thread stacks, import state and exception frames. `rt_frame_enter`, `rt_resume` and `rt_fault_install` participate in fault routing. The fixture bridge catches only the generated `rt_trap` on iOS with the pinned Darwin `_setjmp/_longjmp` declarations. It installs no fault handler. Upstream `apps/baremetal-ios/src/memcheck.rs` separately exercises reservation and commitment via `baremetal-platform/src/macos/mem.rs::reserve` / `commit`. Reserving a guest VA range and touching its pages are separate operations. Future budgets must be based on measured process headroom and resource use. |
| Windows integration | `tools/lift-win/lift_win.py::main` builds the same lifter and compiles the emitted C on Windows. The fork uses synthetic C declarations under `tools/ios/sysroot/usr/include` and system link interfaces from `tools/ios/link_stubs.py`. `tools/ios/build_ipa.py` packages lifted dylibs and `apps/baremetal-ios/src/lift.rs::open` loads in-bundle libraries. MetalCity uses the pinned declarations, its own small link interface, and its own tested IPA packaging path for this fixture. |

The bridge sets RCX and RDX from the two input values, aligns guest RSP to the Windows x64 entry convention, provides a synthetic return slot and shadow space, and invokes the generated table entry. It checks returning RSP, stack guards and the zero-extended RAX result. Each call uses a cleared 656-byte `Cpu`. ABI v1 exposes `uint32_t metalcity_aot_abi_version(void)` and `int32_t metalcity_aot_run(uint32_t seed, uint32_t count, uint32_t *output)`. The wrapper limits the loop count to 32. The Windows differential module is a COFF-based DLL compiled from the emitted C. The iPhone module is an ARM64 Mach-O dylib compiled from the same C. ARM64 execution uses only signed bundle code and no JIT.

The fork's applicable GPL-3.0-or-later notices remain relevant for its emitted runtime headers, generated units and any future reused runtime source. Retain the pin, original fixture source and build scripts, and preserve third-party notices and corresponding source as applicable to distribution. The project is GPL-3.0-only. The optional Apple SDK and its stubs remain private inputs governed by their own terms.

## Build and package on Windows

Use x64 Windows PowerShell or PowerShell 7, x64 Python 3.11+, Git, Rustup with Rust `1.98.1` MSVC, Visual Studio C++ Build Tools and a Windows SDK for Rust's host linker. Use LLVM 21.1.8 with `clang.exe`, `lld-link.exe`, `ld64.lld.exe`, `llvm-objdump.exe` and its Clang resource headers. The Windows SDK is separate from the optional authorized iPhoneOS SDK. The fixture's default iOS link uses the pinned upstream declarations and a restricted `libSystem` link interface. Use `-SdkRoot` or `METALCITY_IOS_SDK` for authorized iPhoneOS headers and stubs. That optional mode still needs a local build with the actual SDK. [LLVM Windows release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-21.1.8)

Run the build from the repository root in PowerShell. The script reuses a complete developer-shell library environment or locates the installed x64 MSVC linker, runtime libraries and Windows SDK with Visual Studio Installer metadata. If the upstream checkout is missing, the builder clones the named repository and checks out the pinned revision. For an existing checkout it checks the pin and rejects tracked changes. Use `-Upstream` to select another clean checkout of the same revision. Pass `-KeepIntermediates` to retain the PE DLL, generated C, emitted ABI files, objects and host differential DLL. Stable builds reuse the validated library when the build inputs and hash match. Cargo also reuses its build directory.

```powershell
$env:METALCITY_LLVM_BIN = 'C:\Program Files\LLVM\bin'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-fixture.ps1 -KeepIntermediates
python -m unittest discover -s tools/windows -v
```

The local LLVM 21.1.8 PE fixture SHA-256 was `6de1ea49ecb384c52c00580510625ee7bdfbec4fc2aaae7d390579e2296682d2`. The build records the actual input, emitted source hashes and sizes, toolchain identities and unsigned ARM64 module SHA-256 in `aot-build-manifest.json`. The 134 host checks include zero iterations, even and odd counters, UINT32 wraparound and the maximum loop count. The six phone cases have expected results 7, 268, 292, 145, 16 and 2147485767.

Run **BareMetalVI AOT Subsystem CI** with its default inputs. The Windows job runs the pinned CPU recompiler tests, generates the same synthetic PE and validates the build and host differential. It uploads logs and manifest evidence. The reusable macOS job builds the generic app and runs its simulator suite, including the absent-framework checks. CI publishes no AOT library for the device test.

Extract `MetalCity-generic-unsigned.ipa` from the `windows-ios-toolchain` artifact to `build/windows-aot`. Package the module built on your own Windows machine.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\package-aot-test.ps1 -GenericIpa .\build\windows-aot\MetalCity-generic-unsigned.ipa
```

The output is `build/windows-aot/MetalCity-aot-unsigned.ipa`. It contains `Frameworks/MetalCityAOT.framework/MetalCityAOT` and `AOTManifest.json` in the same framework. Packaging requires the unsigned Windows manifest and checks the library hash and size, iOS ARM64 platform, install name, regular ABI exports and libSystem dependency. The input IPA is preserved. To include the prior handwritten C control in the same test, first package it into the new generic IPA using `package-test-ipa.ps1`, then use that unsigned IPA as the AOT packager's `-GenericIpa`. Both frameworks use separate bundle paths.

## Standalone iPhone acceptance

1. Import `MetalCity-aot-unsigned.ipa` into **SideStore → My Apps → +**. Use the same developer team for app and nested framework signing. Launch MetalCity from its own Home Screen icon. Use the [verified SideStore route](WINDOWS_AOT_TOOLCHAIN.md#sign-install-and-test). No game or external SSD is needed for the AOT fixture.
2. Tap **CPU Toolchain → Run recompiled x86-64 test**. Expect `Library load: PASS`, both AOT symbols resolved, `AOT ABI: PASS, v1`, six matching expected and actual values, and `AOT output validation: PASS, 6/6`. The log distinguishes the unsigned module hash in the embedded manifest from the installed executable hash after signing. Footprint and headroom are measured before and after the diagnostic.
3. Run **Run native code probe** and **Run native Metal compute check**. If the handwritten Windows framework is also embedded, run **Run Windows-built ARM64 library test**. SSD Probe and Shader Lab remain available for independent regression checks. For an additional converter-cache regression, use the converter-enabled Shader Subsystem CI artifact from the same commit as the unsigned base and preserve every nested signature during signing.
4. For an issue, include the Actions run URL, `aot-build.log`, `aot-build-manifest.json`, `aot-macho-inspection.txt`, the packager's JSON, and the complete **Copy log** output. Include the phone model, iOS version and direct SideStore installation confirmation. For CI failures return `aot-windows-ci.log` or `windows-ios-toolchain.log`. For installation or loading failures return the exact message. ABI errors and guest runtime status values appear in the app log.

## ABI v2 runtime fixture

`aot_runtime_guest.s` initializes a word to 41 and includes three real PE DIR64 records for a data pointer and two function pointers. The selected path uses RIP-relative loads, integer moves and arithmetic, compare and conditional branches, `LEA`, stack adjustment, indirect `CALL` and `RET`. LLVM independently checks the register-indirect call and the RIP-relative call's actual IAT address. The Windows builder stores the original PE, disassembly, tool versions, source hashes and generated-unit hashes alongside the ARM64 module hash. The checked lift uses the compiler's unchanged instructions and dispatch table, with a header substitution that routes its seven emitted memory operations into bounded helpers.

The linker produces a 24 KiB PE image with headers, `.text`, `.rdata` with the import tables, initialized `.data`, `.pdata` and `.reloc`. The builder embeds a read-only template. Each diagnostic call copies it into a writable image, uses a separate 512-byte guarded stack and clears a 656-byte `Cpu`. The framework records the 48-byte result structure and runtime metadata separately. Guest addresses derived from the PE are reduced to RVAs and checked before referencing host storage or resolving generated code. The upstream `H(va)` projection uses the mapped image. DIR64 fixups run before the guest enters and require valid block sizes, aligned and in-bounds unique destinations, image-local preferred pointers and nonoverflowing arithmetic. The Windows tests exercise both signs of delta and reject bounds, block size, type, alignment and address overflow.

BareMetalVI's indirect call pushes a guest return address and spills registers to `Cpu`. The bridge validates the return slot, then invokes only either of the two allowed `rt_table` entries. Guest reads are confined to initialized data and the exact IAT slot. The bridge checks the returning stack pointer and guard values. A per-call lock and one-dispatch budget bound the fixture's single-threaded, loop-free execution.

The builder validates `metalcity_imports.dll!metalcity_host_transform` as the sole named PE import. The bridge places a non-executable token in the IAT, resolves it to the built-in `uint32_t(uint32_t)` function, reads ECX, writes the zero-extended EAX result to RAX, and consumes the guest return slot. The guest XOR after the call proves it resumed. The rejection modes exercise missing binding and unsupported signature explicitly. The bridge implements ABI v2 in its own framework and exports only `metalcity_aot_runtime_version` and `metalcity_aot_runtime_run`.

### Build, install and test ABI v2

1. Run **BareMetalVI AOT Subsystem CI** with its default inputs. The Windows job runs the recompiler tests and both fixture builds. Its `baremetalvi-aot-windows-evidence` artifact contains the synthetic PE, disassembly, reports and manifests. The macOS job builds the unsigned generic app and runs its simulator suite, including the missing-framework probe.
2. Extract `MetalCity-generic-unsigned.ipa` from the same commit's `windows-ios-toolchain` artifact into `build/windows-aot-runtime`. In PowerShell from the repository root, run the commands below. Set the LLVM path to your LLVM 21.1.8 installation and omit `-KeepIntermediates` for routine builds.

   ```powershell
   $env:METALCITY_LLVM_BIN = 'C:\Program Files\LLVM\bin'
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-runtime-fixture.ps1 -KeepIntermediates
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\package-aot-runtime-test.ps1 -GenericIpa .\build\windows-aot-runtime\MetalCity-generic-unsigned.ipa
   ```

   The packaged output is `build/windows-aot-runtime/MetalCity-aot-runtime-unsigned.ipa`. To test ABI v1 in the same install, first run `package-aot-test.ps1` against the fresh generic IPA with your v1 module, then use that unsigned IPA as the v2 packager input. The two framework paths are distinct.
3. Import the IPA through **SideStore → My Apps → +**, wait for installation, and open MetalCity iOS from its own Home Screen icon. Follow the [signing procedure](WINDOWS_AOT_TOOLCHAIN.md#sign-install-and-test) so the app and nested frameworks use the same team. The fixture is bundled and needs no external SSD.
4. Tap **CPU Toolchain → Run AOT runtime test**. Expect ABI v2, three relocations with a nonzero delta, relocated result 48, indirect results 67 and 151, and typed import argument 48 and return 257, followed by guest output 427. The two invalid indirect targets should return status 4, missing import status 5, and unsupported signature status 6. The diagnostic reports load time, execution time, footprint and headroom. The expected summary is `Runtime output validation: PASS, 8/8`.
5. For an issue, include the Actions run link, `aot-runtime-build.log`, `aot-runtime-build-manifest.json`, `aot-runtime-macho.txt`, the packager's JSON and the phone's full **Copy log** output. Include iPhone model, iOS version and SideStore signing method. For CI failures also include the failing job log.

ABI v2 supports this fixture's PE layout, three relocations, two leaf targets and one import signature. General executable loading, module dependency graphs, additional signatures, TLS, exceptions, arbitrary guest memory and Xbox APIs require separate runtime work. The initial target remains newer iPhones with at least 8 GB of physical RAM, with the base iPhone 17 as the primary test device. Future Apple Silicon Mac support remains research.

## ABI v3 cross-module fixture

The Windows fixture performs a shared resolver preflight before lifting. The parsed IAT slot and terminal export RVA must match the existing ABI v3 fixture parser. The iOS ABI and runtime bridge remain unchanged. [Static resolver](REAL_TITLE_COMPATIBILITY.md)

**CI VERIFIED.** Run 51861859625 passed 28 Windows recompiler tests, 21 Python tests and 23 macOS simulator tests. The generic iOS build succeeded. Both modules lifted without stubs and eight native comparisons and nine rejection cases passed.

**DEVICE VERIFIED.** On the iPhone 17 running iOS 27.3, the signed framework loaded in 16.352 ms. The two-module diagnostic passed 10/10. Each image had one DIR64 relocation. The guest resolved the DLL export at 0x20001000, completed two calls and returns, read DLL-owned data twice, and produced 38, 131 and 167. All nine rejection cases passed. Execution took 0.143 ms and the full diagnostic took 20.474 ms. Footprint was 25.7 MB and sampled headroom was 3.27 GB before and after. The PE and unsigned framework hashes matched the Windows manifest. [CI run](https://github.com/Fatber4/metalcity-ios/actions/runs/51861859625)

**WINDOWS VERIFIED.** BareMetalVI independently lifted one function from each synthetic PE with zero stubs. Eight seed cases matched native x86-64 execution and independent arithmetic. Nine dependency rejections and the invalid-argument tests passed. Windows linked and validated a 99,808-byte unsigned iOS ARM64 framework and packaged it into an earlier generic IPA for an archive test. The app containing the new diagnostic still requires the branch's CI build and a signed iPhone run.

`game.exe` imports `engine.dll!engine_transform` through two actual RIP-relative IAT calls. The engine computes `3 * input + 17` with 32-bit wraparound, reading 17 through its own relocated pointer. The caller passes the first result back into the engine, then adds its own relocated constant 29 and the saved seed. The build compares the caller with a native Windows DLL linked from the same caller object and the original engine DLL. It lifts the actual EXE and DLL separately. The pinned lifter rejected the original 32-bit addressing form of `LEA` in the engine, so the fixture uses an immediate `IMUL` for the same arithmetic.

The bridge uses the pinned `rt_unit.c` records and each unit's own `IMG`, generated `RtEntry` table, and PE RVA. Upstream `crates/baremetal-recomp/src/rt_host.c::rt_image_add` and `rt_dispatch` establish the per-image ownership and call conventions. The fixture uses a two-entry registry and a checked `H(va)` projection into synthetic guest address space. Windows namespaces the generated symbols at compile time so both units fit in one signed framework. The build validates the PE exports independently against the lifter's export listing and verifies both IAT call instructions and return RVAs in LLVM disassembly.

The EXE maps at guest VA `0x10000000`, the DLL at `0x20000000`, and the 512-byte stack at `0x30000000`. Each image has 24 KiB of separate backing storage, one DIR64 fixup, and a distinct compiled address projection. The registry rejects overlaps, range overflow, duplicate normalized names, and mismatched module ABIs. The import resolver folds ASCII case in the DLL name, matches the export name case-sensitively, and writes the resolved guest VA into the IAT. Dispatch uses that address to select the exact signed table entry. Guest memory access is checked against the active module and fixed stack slots. The bridge shares one Win64 CPU state across the boundary, checks both caller return slots against disassembly, and verifies that RSP and saved RBX survive both calls.

ABI v3 exports `metalcity_aot_multimodule_version` and `metalcity_aot_multimodule_run` in `MetalCityAOTMultiModule.framework`. It has a separate 88-byte result structure reporting the guest bases, export address, relocation counts and deltas, engine reads and return values. ABI v1 and v2 have separate framework paths and controls. The registry handles this synthetic two-module layout and one typed import. A general loader still needs dependency graphs, more relocation and import forms, broader address handling, TLS, initialization, exception handling and Xbox API implementations.

### Build, install and test ABI v3

1. Run **BareMetalVI AOT Subsystem CI** with its default inputs. Download `windows-ios-toolchain` from that run and extract `MetalCity-generic-unsigned.ipa` to `build/windows-aot-multimodule`. The `baremetalvi-aot-multimodule-windows-evidence` artifact contains both synthetic PEs, their inspections, the build log, the Mach-O report and the manifest. Build the device framework locally.
2. From the repository root in PowerShell, run the following. Substitute the path to your LLVM 21.1.8 bin directory if needed.

   ```powershell
   $env:METALCITY_LLVM_BIN = (Resolve-Path .\.external\llvm-21.1.8\bin).Path
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\build-aot-multimodule.ps1 -KeepIntermediates
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\windows\package-aot-multimodule.ps1 -GenericIpa .\build\windows-aot-multimodule\MetalCity-generic-unsigned.ipa
   ```

3. Import `build/windows-aot-multimodule/MetalCity-aot-multimodule-unsigned.ipa` in **SideStore → My Apps → +**, then launch it from its Home Screen icon. To test multiple ABI versions in one install, add their frameworks to successive unsigned copies of the same generic IPA before signing.
4. Tap **CPU Toolchain → Run multi-module AOT test**. For seed 7 expect two registered images and one nonzero-delta fixup each. Expect `engine.dll!engine_transform` at guest VA `0x20001000`, two calls and returns, two engine data reads, intermediate values 38 and 131, and final output 167. The nine rejection modes should pass, ending in `Multi-module validation: PASS, 10/10`.
5. For an issue, include the Actions run link, `aot-multimodule-build.log`, `aot-multimodule-build-manifest.json`, `aot-multimodule-macho.txt`, the packager's JSON, and the complete iPhone **Copy log** output. Include the phone model, iOS version, and any signing or loading error.


The large-file streaming diagnostic extends the selected-folder guest path with real reads across 4 GiB, seeded requests and separate quick and sustained runs. [Large-file guest streaming](GUEST_LARGE_FILE_STREAMING.md)


The Xbox system-library fixture exercises three named Kernel32 timing APIs with the pinned BareMetalVI-iOS recompiler. [Named system library imports](XBOX_SYSTEM_LIBRARIES.md)
