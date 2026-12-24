# SSD Probe

A small iOS proof of concept for selecting a folder on an external SSD and reading a file directly from that folder. It reads a bounded 256 MiB sequential sample, then performs 256 scattered reads each at 4 KiB, 64 KiB, and 1 MiB. The 30-second quick stream uses a 256 MiB rolling cache. The five-minute memory stress stream grows its rolling cache toward 5 GiB, capped to leave about 1 GiB of the app's starting memory headroom. Both read random 1 MiB chunks, replacing old chunks as new data arrives, while a simple Metal clear loop renders. An early EOF or read error fails the stream check. It reports read throughput, random-read latency, memory footprint, available app-limit headroom, and renderer FPS. OS and device caching can affect the random-read figures. It does not create an app-container copy.

The live diagnostics show the current process's physical memory footprint and the remaining memory headroom under its current app limit. During sustained streaming, the event log records both every 256 MiB read and once more if the probe fails. Each read buffer is scoped to an autorelease pool so it can be reclaimed before the next chunk. In LiveContainer, these values describe LiveContainer's process rather than an isolated guest-app process. The available-memory value is advisory and is not the phone's total free RAM.

The project requests Apple's increased-memory-limit entitlement for a future signed standalone build. The current GitHub workflow disables code signing, so it cannot grant the entitlement. A provisioning profile must authorize it, the device must support it, and LiveContainer may continue to enforce the host process's limit.

## Build

GitHub Actions generates the Xcode project with XcodeGen and builds an unsigned iPhone app artifact. The artifact proves the project compiles; it is not signed and cannot be installed on an iPhone as-is. Device testing needs a signing and installation path, plus the physical SSD and iPhone.

## Run

1. Put a large test file in a folder on an SSD formatted for iPhone external storage.
2. Connect the SSD to the iPhone and open SSD Probe.
3. Tap **Choose SSD folder…** and select that folder in the Files picker.
4. Keep the drive connected while the app scans and reads the largest non-empty file.
5. Choose Quick test for the existing SSD stream, or 5-minute mixed test for SSD reads plus CPU cache, Metal buffers, and compute work. Record the sequential result, three random-read block-size results, and stream result. Repeat after reconnecting the SSD.

The probe holds a bounded rolling set of loaded chunks rather than a whole game file. The quick test uses a 256 MiB CPU cache. The five-minute mixed test targets up to 5 GiB total, split roughly 80% into the SSD-read CPU cache and 20% into staged shared Metal buffers, while keeping about 1 GiB of reported app-limit headroom. It runs a tiny synthetic compute shader against one buffer while continuing random SSD reads. This is a memory-pressure experiment, not a reproduction of GTA VI's actual asset requests or renderer. Metal resources on iPhone use unified memory, so the split describes resource types rather than separate RAM pools. iOS or LiveContainer may still terminate the process under memory pressure. The test checks sustained reads, cache replacement, Metal allocation, and compute submission; it does not establish game compatibility, playable performance, or electrical power margin. Verify file-provider access and throughput on the target iPhone and drive.
