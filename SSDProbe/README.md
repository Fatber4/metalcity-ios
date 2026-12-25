# SSD Probe

SSD Probe is an iOS prototype for measuring reads from a user-selected folder on an external SSD. Direct, in-place external-SSD access is the current storage goal. Reading game data already stored on iPhone internal storage may be considered as a later option; this probe does not implement that path.

The probe tests storage and memory behavior only. It does not load Xbox executables, translate console shaders, or run GTA VI.

## ARM64 AOT execution probe

The app includes a small C function compiled as part of the iOS app and a button that calls it, checks a repeatable result, and reports whether the function was compiled for ARM64. This is a narrow integration probe for native code linked into the app. It does not test a runtime x86-64 translator, executable-memory allocation, dynamically generated code, Xbox APIs, or game compatibility.

The **Native Metal compute baseline** compiles an app-owned MSL kernel, dispatches 64 elements, and verifies all results. It logs the Metal device name, GPU families known to the build SDK, unified-memory capability, recommended working-set size, compile/pipeline time, and dispatch/wait time. If the build SDK predates a newer family enum, the log says that family could not be queried. This is native MSL execution only; it is not evidence that an RDNA2 shader translates or runs.

## Shader subsystem status

The current service validates bounded DXBC/DXIL container structure, rejects unverified input formats, defines explicit translation outcomes, and uses an internal Application Support cache on the iPhone keyed by bytecode hash, compiler/backend versions, options, architecture, GPU compatibility, and Metal library format. Cache output writes are atomic and cache data is size-limited. Metal pipeline state objects remain in memory; pipeline metadata and Metal binary archives have separate cache kinds and locations. Binary archive reuse across macOS and iPhone is not assumed.

The BareMetalVI GFX10 compiler is selected for a host-side probe but has not been linked or built for iOS. The service returns `backendUnavailable` for recognized DXIL while no real converter backend is linked. Unknown bytes are not called valid RDNA2 code. See [`docs/RDNA2_TRANSLATOR_RESEARCH.md`](../docs/RDNA2_TRANSLATOR_RESEARCH.md), [`docs/RDNA2_COMPILER_PROBE.md`](../docs/RDNA2_COMPILER_PROBE.md), [`docs/TRANSLATOR_COMPARISON.md`](../docs/TRANSLATOR_COMPARISON.md), [`docs/APPLE_METAL_CONVERTER.md`](../docs/APPLE_METAL_CONVERTER.md), [`docs/IOS_COMPATIBILITY.md`](../docs/IOS_COMPATIBILITY.md), and [`docs/TRANSLATOR_LICENSES.md`](../docs/TRANSLATOR_LICENSES.md).

## Shader Lab v0.1

Shader Lab's target is to compile shaders on the iPhone: BareMetalVI's GFX10 frontend emits DXIL, Apple's in-process `libmetalirconverter` API converts it to a Metal library, and the app stores that library in the target iPhone's internal app cache. The current diagnostic is still a temporary device harness that accepts a packaged `.metallib`; it does not implement runtime GFX10 or DXIL compilation. CI artifacts are synthetic compiler inputs/evidence, not the production converted shader cache. The current fixture contract is documented in [`Resources/ShaderLab/README.md`](Resources/ShaderLab/README.md).

The temporary harness checks compiler/IR/DXIL/converter provenance fields and a Metal-library hash, loads the named compute function, dispatches it over 64 inputs, validates results, writes the library to the versioned cache in iPhone internal app storage, then reloads and dispatches the cached copy. The target runtime path will perform GFX10-to-DXIL and DXIL-to-Metal conversion on-device before the same load, validation, and cache stages. A missing resource reports stages 2?5 blocked and stages 6?10 not run; it never substitutes the native MSL control. A manifest is provenance, not standalone proof; translation success requires actual on-device conversion, dispatch, and readback on the iPhone 17 reference device; broader support requires testing each intended later iPhone generation.

**Current state:** temporary packaged-library device harness; BareMetalVI synthetic compiler suite, per-test DXIL mapping, 122-source export, and the synthetic `ldexp` fixture exporter are CI verified. The pinned helper emitted a 2,748-byte structurally valid DXIL container from a 28-byte GFX10 input and recorded eight expected-value cases. No Apple conversion or iPhone dispatch has run. The production goal is compiling GFX10 and converting DXIL on iPhone, then storing the resulting library in the target iPhone's internal app cache; the current harness ABI and packaged-library path do not implement this yet. MetalCity iOS selects GPL-3.0-only in the root [`LICENSE`](../LICENSE), compatible with BareMetalVI's GPL-3.0 project license. The pinned source's transitive crate licenses still need auditing. See [`docs/RDNA2_COMPILER_PROBE.md`](../docs/RDNA2_COMPILER_PROBE.md) for run evidence and next gate.

The [Build ARM64 AOT Probe workflow](../.github/workflows/aot-arm64-probe.yml) builds an unsigned iOS device app and verifies that its executable has an ARM64 slice. CI cannot execute the iOS app, so it does not establish that the C function runs on iPhone. Install the artifact using the project’s normal signing or sideloading route, open SSD Probe, tap **Run native code probe**, and copy the diagnostic log. A `PASS` line from an actual iPhone run is the device evidence for this probe. If using LiveContainer, include that detail with the log.

## Device GPU validation procedure

1. Run **Shader Subsystem CI** in GitHub Actions and download the unsigned IPA from `shader-subsystem-ci` after the build stage completes.
2. Sign or sideload that IPA using the same installation path used for earlier SSD Probe builds.
3. On the iPhone, tap **Run native Metal compute check**. No SSD folder is needed for this test.
4. Confirm the log reports library load, pipeline creation, dispatch, and output validation as `PASS`, with `64/64` values. Record the device identifier, GPU name/families, iOS version, installation method, and full copied log.
5. Also tap **Run native code probe** to verify the bundled C function call, then send both logs and the GitHub workflow URL.

This procedure verifies the app's native MSL and linked C probes on the device. It does not validate GFX10 decoding, Apple converter integration, Xbox shader semantics, or GTA VI compatibility.

## Run Shader Lab v0.1

1. Trigger **Shader Subsystem CI** from the repository's Actions tab (`workflow_dispatch`, no inputs).
2. Check `shader-subsystem-ci.log`. In the current checkout, stages 2–5 are explicitly `BLOCKED` and stages 6–10 are `NOT RUN`; the app bundle has no compiler-generated fixture yet.
3. If CI later reports the full fixture set as configured, install `SSDProbe-shader-diagnostic-unsigned.ipa` on the iPhone using the existing signing/sideloading path, open **Run translated shader test**, and copy the app log.
4. Send the workflow URL, `shader-subsystem-ci.log`, and the copied iPhone log. A device success requires stages 2–10 to be backed by the pinned compiler build log and the translated library to dispatch with all expected values correct. The native Metal control alone does not count.

The app's current run can validate that it compiles and packages and that its no-fixture path reports blocked stages. It cannot yet execute an RDNA2-translated shader. The [RDNA2 Compiler Probe](../docs/RDNA2_COMPILER_PROBE.md) separately runs upstream synthetic compiler tests and audits dumped DXIL on macOS; it does not convert or execute that output.

## Tests

After selecting a folder, the app scans it for the largest non-empty file and runs a bounded sequential sample, followed by 256 scattered reads at each of 4 KiB, 64 KiB, and 1 MiB.

- **Quick test · 30 sec** reads random 1 MiB chunks into a 256 MiB rolling CPU cache while the Metal clear-loop view is active.
- **5-minute mixed test** continues random SSD reads into a rolling CPU cache, allocates shared Metal buffers in 32 MiB stages, and repeatedly runs a small compute shader against one buffer. It targets up to 5 GiB total, roughly 80% CPU cache and 20% Metal buffers. The target is capped using app-limit headroom reported at test start, with a 128 MiB planning margin above a 1 GiB reserve. During the run it samples memory and thermal state about once per second and stops if two consecutive samples report less than 1 GiB of app-limit headroom; it checks the reserve again at completion. A process can still be terminated between samples, especially in LiveContainer.

Metal on iPhone uses unified memory. The CPU and Metal portions are different resource types, not separate pools of physical RAM. The synthetic workload is useful for stressing the app’s SSD and memory path; it does not represent a game renderer or predict game compatibility.

## Run on iPhone

1. Connect the external SSD and open SSD Probe.
2. Tap **Quick test · 30 sec** or **5-minute mixed test**. The Files folder picker opens.
3. Select the folder on the SSD containing your test file and tap **Open**.
4. Keep the SSD connected until the test finishes. The app selects the largest non-empty file in that folder.
5. Save or copy the diagnostic log if a read, allocation, or compute operation fails.

When using LiveContainer, enable its **Fix File Picker** option for SSD Probe. The legacy picker behavior may copy selected files into the app’s Inbox instead of providing the external folder for in-place reads.

The random-read figures can be affected by iOS and device caches. The log reports compute dispatch count and summed command wait time, sampled minimum headroom, current and peak thermal state, and memory footprint. Thermal state is an iOS category, not a temperature measurement. The memory footprint and app-limit headroom are process-level diagnostics, not total free iPhone RAM. In LiveContainer, the reported process is LiveContainer, so the numbers include the host process rather than an isolated guest app. The test checks access and memory stress; it does not measure SSD power margin.

## Build with GitHub Actions

You can build SSD Probe locally on a Mac with Xcode and XcodeGen; follow the [macOS build tutorial](../docs/BUILDING_ON_MACOS.md). The primary path is the [Build SSD Probe workflow](../.github/workflows/ssd-probe.yml), which runs on a GitHub-hosted macOS runner. A Mac is optional for building the project.

The workflow installs XcodeGen, generates the Xcode project, builds for iPhone, packages an unsigned IPA, and uploads the `ssd-probe-unsigned-ipa` artifact.

To build it, push a commit that changes `SSDProbe/**` or the workflow file, or start the workflow manually from the repository’s **Actions** tab. Download the artifact from a successful run. It is unsigned; install it using a signing or sideloading path supported by your setup. A successful workflow run confirms compilation and packaging, not device behavior.

For the ARM64 probe milestone, run [Build ARM64 AOT Probe](../.github/workflows/aot-arm64-probe.yml). It produces the `aot-arm64-probe-ci` artifact with the unsigned IPA and CI log. Choose **Run workflow** with the default branch and no additional inputs. Send back the workflow run URL, `aot-probe-ci.log`, and the app’s copied diagnostic log after the iPhone run.

For container/cache tests and the shader diagnostic IPA, run [Shader Subsystem CI](../.github/workflows/shader-subsystem.yml) from **Actions → Shader Subsystem CI → Run workflow** with the default branch and no inputs. Download `shader-subsystem-ci`; it contains `shader-subsystem-ci.log` and, if the build stage completed, `SSDProbe-shader-diagnostic-unsigned.ipa`. The log must still say RDNA2 translation is blocked until an actual compiler backend and fixture are integrated.

## Memory entitlement

The project requests Apple’s increased-memory-limit entitlement for a future signed standalone build. The current workflow disables code signing, so it does not grant that entitlement. A provisioning profile must authorize it, the device must support it, and LiveContainer may still apply the host process’s memory limit.
