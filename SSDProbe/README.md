# SSD Probe

SSD Probe is an iOS prototype for measuring reads from a user-selected folder on an external SSD. It reads files in place through the iOS document picker and does not copy the selected game folder into the app container.

The probe tests storage and memory behavior only. It does not load Xbox executables, translate console shaders, or run GTA VI.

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

The workflow is [Build SSD Probe](../.github/workflows/ssd-probe.yml). It installs XcodeGen, generates the Xcode project, builds for iPhone, packages an unsigned IPA, and uploads the `ssd-probe-unsigned-ipa` artifact.

To build it, push a commit that changes `SSDProbe/**` or the workflow file, or start the workflow manually from the repository’s **Actions** tab. Download the artifact from a successful run. It is unsigned; install it using a signing or sideloading path supported by your setup. A successful workflow run confirms compilation and packaging, not device behavior.

## Memory entitlement

The project requests Apple’s increased-memory-limit entitlement for a future signed standalone build. The current workflow disables code signing, so it does not grant that entitlement. A provisioning profile must authorize it, the device must support it, and LiveContainer may still apply the host process’s memory limit.
