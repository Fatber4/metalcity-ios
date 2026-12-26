# On-device Metal Shader Converter

## Two forms

Apple documents two forms with the same core conversion capability:

1. **`metal-shaderconverter` command-line tool** — a macOS build-time tool that reads DXIL and emits a Metal library (`.metallib`). This is appropriate for a reproducible macOS CI conversion job when a valid DXIL fixture exists. It is not an iOS executable and must not be bundled as an app command-line tool.
2. **`libmetalirconverter` C API** — a library interface usable from C, Objective-C, or Swift. Apple's version history lists iOS support beginning with converter 3.1. The iOS app could potentially convert DXIL in-process if the active iOS SDK exposes the API and the target device supports the emitted features. That must be verified in the generated app and on physical hardware.

Apple's docs show `IRCompilerCreate`, `IRObjectCreateFromDXIL`, compile/link, and retrieval of Metal library bytecode. The resulting library is then loaded with a Metal device API and used to create pipeline state. The converter does not decode AMD GFX10/RDNA2 instructions; an upstream frontend must generate valid DXIL first.

## Runtime shape

```text
BareMetalVI GFX10 frontend (linked adapter verified on the iPhone 17 synthetic fixture)
    -> DXIL bytes
    -> libmetalirconverter (candidate iOS path)
    -> Metal library bytes
    -> MTLDevice.makeLibrary(data:)
    -> compute/render pipeline state
    -> command buffer dispatch and readback
```

The project's target is the `libmetalirconverter` C API inside the iOS app. The command-line tool is useful only as an optional host-side comparison; CI-generated `.metallib` files are not the production distribution path. Runtime conversion on iPhone must be measured and verified on device, including failures and memory/thermal cost.

## Compatibility checks

- The app currently targets iOS 17. Apple's page says converter-produced Metal libraries require Argument Buffers Tier 2 and macOS 14/iOS 17 or newer for the documented feature set.
- Availability of the C library in the selected Xcode/iOS SDK, linker settings, runtime availability, and the iPhone's Metal feature support remain to be tested.
- Query required Metal features from `MTLDevice` at runtime where the API allows it. The iPhone 17 reference-device test does not establish feature support across later iPhone models; do not infer device support from a Mac runner.
- Do not assume macOS Metal binary archives or compiled pipeline state artifacts can be reused on iPhone. Use device- and compatibility-specific cache keys and validate archive behavior on-device.

## Current status

**IMPLEMENTED** — The opt-in device build links Apple's converter. The app compiles the bundled GFX10 fixture at runtime, converts its verified DXIL, and uses the converter's Metal library bytes directly for loading. The existing DXIL-only and native Metal diagnostics remain available.

**LOCALLY VALIDATED** — The pinned dependency archive and iOS slice hashes matched. The actual Mach-O load commands identify ARM64 iOS, minimum OS 13.0.0, SDK 26.4.0, `@rpath/libmetalirconverter.dylib` and system dependencies only. The matching headers report converter 4.0.1. The base iPhone 17 also passed translated GPU readback in three iterations.

**Historical CI repair** — Commit `707ef60` exposed a Swift heap-size mismatch and ShellCheck SC2337. The checked integer conversion and captured dependency output resolved the reported build blockers. The subsequent converter-enabled build succeeded.

**DEVICE VERIFIED** — The supplied base iPhone 17 log reports 3/3 uncached iterations, 1,536 exact matches across 24 dispatches, intact guards and 94.82 ms total. Conversion took 8.47, 0.93 and 0.79 ms. First pipeline creation took 61.70 ms. Footprint was 27.4 MB before and 42.7 MB after cleanup, with 5.96 GB minimum sampled headroom. The converter-enabled CI build and packaging succeeded. The later cache result is recorded below.

The supplied CI logs also report a Node.js 20 deprecation warning for `actions/checkout@v4` and `actions/upload-artifact@v4`. The warning was non-blocking in those runs.

## SDK and packaging

Apple lists `libmetalirconverter` on iOS beginning with version 3.1. The particular build used here is 4.0.1 from the 4.0 beta 2 package. The app targets iOS 17 and checks Argument Buffers Tier 2. Apple lists DXIL shader models 6.0–6.6. The pinned fixture's DXIL program header identifies compute SM 6.6 (`0x00050066`). Actual compatibility with this device converter remains a runtime test. [Apple converter documentation](https://developer.apple.com/metal/shader-converter/)

The workflow downloads a [pinned redistributable archive](https://github.com/intraducine/iridium/releases/tag/deps-metal-shader-converter-4.0-beta2) containing the Apple package's unmodified dylibs, headers and notices. `tools/prepare_metal_shader_converter.py` checks the archive and iOS library SHA-256 and validates the platform, deployment version, install name and dependencies. It stages the iOS slice and includes only. For an offline copy, download `metal-shader-converter-4.0-beta2-apple.tar.gz` from that release and pass `--archive <file>`. The original Apple installer is available through [Apple Developer Downloads](https://developer.apple.com/download/all/?q=Metal%20Shader%20Converter). On macOS, sign in, download the 4.0 beta 2 installer, and use `pkgutil --expand-full` to inspect `MetalShaderConverter.pkg/Payload/usr/local/include` and `lib_iOS/libmetalirconverter.dylib`. The pinned release shows the expected hashes and files. The converter archive and binaries stay outside Git.

The package agreement (EA1844, section 2.B) grants distribution of the dylibs for shader conversion subject to its conditions. Keep the Apple agreement and notices with the device artifact. The header license and acknowledgements accompany the converter notices. This does not resolve source and distribution obligations for every public distribution of the combined GPL app. Review the actual agreement and corresponding-source obligations before making a public release.

The device build adds the converter library search path and `@executable_path/Frameworks` to its runtime search path. The IPA includes the dylib in `Payload/SSDProbe.app/Frameworks`. Use a standalone sideloading method that signs embedded libraries with the app, then signs the app using the matching provisioning profile. The workflow produces an unsigned IPA and the existing simulator lane uses the converter-free configuration.

## Compute fixture and readback

The pinned BareMetalVI fixture lowers to four inline DWORDs at `b0, space0`, a page-table root SRV at `t0, space2` and directly indexed raw-buffer descriptors. The converter reflects the root locations before compilation. Bounds checks are enabled and NaN/Inf optimization is disabled for this fixture. The diagnostic maps one guest page to the shared Metal output buffer, encodes the descriptor pair with the Apple runtime helper, and marks indirect buffers resident for dispatch. The 64 threads write one float bit pattern per lane. All 64 values and the untouched tail are checked for each of the eight upstream `ldexp` cases, including exact overflow and underflow values. The test runs up to three complete iterations and samples footprint and headroom before, after each stage and after teardown.

## GitHub Actions handoff

1. Run **Shader Subsystem CI** from the branch containing these changes and enable `enable_ios_converter`.
2. Download `shader-subsystem-ci` and install `SSDProbe-rdna2-gpu-unsigned.ipa` with signing for the app and nested dylib.
3. Open SSD Probe on the base iPhone 17 and tap **Run translated RDNA2 shader on GPU**. This uses the bundled input and can run with the SSD disconnected.
4. For an issue, include the Actions run URL, `shader-subsystem-ci.log`, `converter-sdk.json`, the full app log, the iOS version and the signing method. If the app fails before displaying its log, include the installation error or iOS crash report. A successful device result includes converter version, stage times, the case comparisons, all three iteration results and the memory snapshots.

## Persistent library cache

Shader Lab stores regenerable libraries under the app's internal `Library/Caches/MetalCity/ShaderLabMetalLibraries`. iOS can reclaim these files and excludes the Caches directory from backups. The default diagnostic budget is 64 MiB total and 16 MiB per library. The cache constructor accepts alternate limits. Cached payloads are Metal libraries. The diagnostic creates the pipeline on every run. [Apple backup guidance](https://developer.apple.com/documentation/foundation/optimizing-your-app-s-data-for-icloud-backup)

The key includes the original shader SHA-256, stage, compiler revision, converter version, options, cache schema, binding ABI and platform, GPU and OS identifiers. Artifact writes and manifest updates use atomic file replacement. A startup scan reconciles missing files and artifacts left by interrupted writes. Reads validate the stored size and hash. The cache evicts least-recently-used entries within its budget. If Metal rejects a cached library, entry point or pipeline, Shader Lab invalidates the entry and attempts a fresh build once.

**DEVICE VERIFIED** — On the base iPhone 17 with iOS 27.3 under LiveContainer installed via SideStore, cold PID 18817 wrote a 5,340-byte library in a 30.89 ms total run. The warm run in PID 18837 loaded a library with the same SHA-256 from disk in a 19.09 ms total run and logged zero compiler and converter calls. Both runs matched all 512 expected values and preserved every output guard. CI commit `89778d1` passed 19 simulator tests and built the converter-enabled IPA.

1. Run **Shader Subsystem CI** with `enable_ios_converter` enabled. Install `SSDProbe-rdna2-gpu-unsigned.ipa` from `shader-subsystem-ci`, signing the app and nested dylib.
2. Leave the external SSD disconnected. Tap **Clear shader test cache**, then **Run cached translated shader**. Expect `Disk cache MISS`, one invocation of each compiler stage, a successful disk write, and 512 exact outputs with guards intact. Use **Copy log** before closing the app.
3. Force-quit from the app switcher. Relaunch the same installation, leave its cache intact, and tap **Run cached translated shader**. Expect a new process PID, the same key and library SHA-256, `Disk cache HIT`, zero invocations of each compiler stage, pipeline creation and 512 exact outputs with guards intact.
4. For an issue, include both full app logs, iOS version, signing method and workflow URL. If the build fails, include `shader-subsystem-ci.log`. If installation or launch fails, include the exact error or crash report.

## References

- [Apple: Get started with Metal shader converter](https://developer.apple.com/metal/shader-converter/)
- [Apple WWDC23: Bring your game to Mac, Part 2 — Compile your shaders](https://developer.apple.com/videos/play/wwdc2023/10124/)
- [Apple WWDC24: Port advanced games to Apple platforms](https://developer.apple.com/videos/play/wwdc2024/10089/)
