# SSD Probe and diagnostic test notes

Open **Diagnostics ? SSD Probe** from MetalCity iOS Home. CPU checks are under **Diagnostics ? CPU and System APIs**, and graphics checks are in **Shader Lab**. [Launcher guide](../docs/LAUNCHER.md)

SSD Probe is an iOS prototype for measuring reads from a user-selected folder on an external SSD. Direct, in-place external-SSD access is the current storage goal. Reading game data already stored on iPhone internal storage may be considered as a later option; this probe does not implement that path.

The app also includes diagnostic probes for native code and synthetic shader translation. Game runtime integration remains planned.

## ARM64 AOT execution probe

The app includes a small C function compiled as part of the iOS app and a button that calls it, checks a repeatable result, and reports whether the function was compiled for ARM64. This is a narrow integration probe for native code linked into the app. It does not test a runtime x86-64 translator, executable-memory allocation, dynamically generated code, Xbox APIs, or game compatibility.

The **Native Metal compute baseline** compiles an app-owned MSL kernel, dispatches 64 elements, and verifies all results. It logs the Metal device name, GPU families known to the build SDK, unified-memory capability, recommended working-set size, compile/pipeline time, and dispatch/wait time. If the build SDK predates a newer family enum, the log says that family could not be queried. This is native MSL execution only; it is not evidence that an RDNA2 shader translates or runs.

The separate **CPU Toolchain** section tests a locally packaged Windows-built ARM64 module. Use the generic IPA and package the fixture before signing. [Windows toolchain and device procedure](../docs/WINDOWS_AOT_TOOLCHAIN.md)

**Run recompiled x86-64 test** in the same section loads the separate BareMetalVI fixture framework and checks six outputs. [AOT build and device procedure](../docs/BAREMETALVI_AOT.md)

## Shader subsystem status

The app includes a bounded DXBC/DXIL container detector, a translation service boundary and a persistent internal shader cache. The new C ABI adapter links the pinned BareMetalVI GFX10-to-DXIL compiler into the app when the configured build succeeds. It supports the synthetic compute fixture's root-constant layout. The general translation service still has no Metal conversion backend.

## Shader Lab v0.1

Tap **Compile synthetic GFX10 fixture** to invoke the linked compiler on the bundled 28-byte input. The diagnostic reports the input hash, compiler duration, output size and hash, structural DXIL validation and sampled process memory. No SSD is needed. The output is released after validation. The opt-in converter build adds a second button for runtime conversion and translated GPU execution. The synthetic translated GPU diagnostic passed 3/3 iterations on the base iPhone 17. Persistent cache reuse passed in a later fresh-process test. The separate native Metal baseline is a control.

Run **Actions → Shader Subsystem CI → Run workflow** on the default branch with no inputs. Download `shader-subsystem-ci` and install the signed or sideloaded `SSDProbe-shader-diagnostic-unsigned.ipa`. Copy the app debug log and include it in any issue report with the workflow URL and compiler manifest. See the [linked compiler audit and handoff](../docs/RDNA2_DEVICE_COMPILER.md). The December 25 build passed all 14 simulator tests. The iPhone 17 run produced 2,748 bytes of DXIL in 2.52 ms with the expected SHA-256.
The [Build ARM64 AOT Probe workflow](../.github/workflows/aot-arm64-probe.yml) builds an unsigned iOS device app and verifies that its executable has an ARM64 slice. CI cannot execute the iOS app, so it does not establish that the C function runs on iPhone. Install the artifact using the project’s normal signing or sideloading route, open SSD Probe, tap **Run native code probe**, and copy the diagnostic log. A `PASS` line from an actual iPhone run is the device evidence for this probe. If using LiveContainer, include that detail with the log.

## Device GPU validation procedure

1. Run **Shader Subsystem CI** in GitHub Actions and download the unsigned IPA from `shader-subsystem-ci` after the build stage completes.
2. Sign or sideload that IPA using the same installation path used for earlier SSD Probe builds.
3. On the iPhone, tap **Run native Metal compute check**. No SSD folder is needed for this test.
4. Confirm the log reports library load, pipeline creation, dispatch, and output validation as `PASS`, with `64/64` values. Record the device identifier, GPU name/families, iOS version, installation method, and full copied log.
5. Also tap **Run native code probe** to verify the bundled C function call, then include both logs in any issue report and the GitHub workflow URL.

This procedure verifies the app's native MSL and linked C probes on the device. It does not validate GFX10 decoding, Apple converter integration, Xbox shader semantics, or GTA VI compatibility.

## Run Shader Lab v0.1

The converter-enabled IPA has separate buttons for the uncached three-iteration GPU check and the persistent cache diagnostic. Follow the [cold-run and relaunch procedure](../docs/APPLE_METAL_CONVERTER.md#persistent-library-cache) to verify disk caching. Both tests use the bundled synthetic compute shader.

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

For the ARM64 probe milestone, run [Build ARM64 AOT Probe](../.github/workflows/aot-arm64-probe.yml). It produces the `aot-arm64-probe-ci` artifact with the unsigned IPA and CI log. Choose **Run workflow** with the default branch and no additional inputs. For an issue, include the workflow run URL, `aot-probe-ci.log`, and the app’s copied diagnostic log after the iPhone run.

For container/cache tests and the shader diagnostic IPA, run [Shader Subsystem CI](../.github/workflows/shader-subsystem.yml) from **Actions → Shader Subsystem CI → Run workflow** with the default branch and leave `enable_ios_converter` off for the baseline IPA. Enable it for the GPU diagnostic IPA. Download `shader-subsystem-ci`; it contains `shader-subsystem-ci.log` and, if the build stage completed, `SSDProbe-shader-diagnostic-unsigned.ipa`. The opt-in build produces `SSDProbe-rdna2-gpu-unsigned.ipa`. Install it using a method that signs its nested dylib, then tap **Run translated RDNA2 shader on GPU**. See the [SDK and device instructions](../docs/APPLE_METAL_CONVERTER.md).

## Memory entitlement

The project requests Apple’s increased-memory-limit entitlement for a future signed standalone build. The current workflow disables code signing, so it does not grant that entitlement. A provisioning profile must authorize it, the device must support it, and LiveContainer may still apply the host process’s memory limit.
