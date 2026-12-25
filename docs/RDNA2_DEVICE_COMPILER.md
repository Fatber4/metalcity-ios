# Linked RDNA2 compiler diagnostic

## Status

**IMPLEMENTED** — A narrow C ABI calls the pinned BareMetalVI shader compiler. The app references it from **Compile synthetic GFX10 fixture**. Only the 28-byte input is bundled. DXIL is generated in memory on invocation and released after validation.

**CONFIGURED** — GitHub Actions builds separate ARM64 device and ARM64 simulator static libraries, links the app, runs the simulator diagnostic and packages an unsigned IPA.

**LOCALLY VALIDATED** — Four Rust bridge tests passed on Windows using the pinned shader and core sources in a reduced workspace. A Windows debug static library was built and called from a C test harness, including buffer release. The local synthetic output was 2,748 bytes and matched the previously recorded host SHA-256. No Apple build or device test was run locally.

**CI VERIFIED** — The earlier isolated iOS Rust crate build and upstream host fixture export have recorded results in [the probe report](RDNA2_COMPILER_PROBE.md). The new static libraries, app linkage and simulator test await a new workflow run.

**DEVICE VERIFIED** — No result yet for this integration. The previously verified native Metal control remains separate.

## Compiler audit

The pinned revision is [36930a80903423245552408fea77ebf63c233739](https://github.com/BareMetalVI/BareMetalVI/tree/36930a80903423245552408fea77ebf63c233739). The upstream `emit::translate_with` entry accepts a DXBC container with native shader metadata. For raw synthetic instructions, the upstream GPU value-test helper constructs a `NativeProgram`, builds IR, structures control flow, tracks resources, raises stage I/O, and calls `emit::emit_with`. The bridge follows that helper with an empty metadata-carrier container. It returns `HostShader.dxil` bytes in a DXBC/DXIL container.

The adapter accepts little-endian GFX10 instruction words for compute shaders with a root-constant layout, a user-SGPR count, resource register bits, X workgroup size, and wave size. It does not parse game containers, infer metadata, or support arbitrary resource layouts or shader stages. The compiler has explicit instruction and resource refusal paths. The selected fixture exercises `v_mov_b32`, `v_ldexp_f32`, `v_lshlrev_b32`, a global store, and `s_endpgm`. The upstream decoder and lowering source define the wider supported instruction set. A decoded instruction can still be refused during later lowering.

The shader crate depends on `baremetal-core`, `thiserror` and `miniz_oxide`; Windows-only dependencies are conditional. The pinned Cargo lockfile and generated dependency tree identify transitive dependencies. Review their licenses and notices before distributing binaries. The project is GPL-3.0-only and the pinned upstream declares GPL-3.0-or-later.

The C ABI rejects null/empty, oversized and misaligned inputs and invalid metadata. Compiler errors return a nonzero status and a bounded message. Unwinding panics are caught at the boundary; allocation failure or process termination cannot be caught. The caller must pass valid pointers and release each successful output with `metalcity_shader_buffer_release`. Release resets the descriptor.

## Synthetic fixture

The input derives from BareMetalVI's pinned `native::tests::split_wave_tests::ldexp_scales_by_an_integer_power_of_two` GPU value test. No game data is used. It is wave64, with 64 threads, five user SGPRs, `s0` holding float32 input bits, `s1` the signed exponent, and `s2/s3` the output descriptor address. Its expected operation is float32 scaling by a power of two, including overflow and underflow cases. The eight source-defined cases and resource contract are recorded by `tools/run_baremetalvi_shader_probe.py`.

The input SHA-256 is `e5ae48fb87de34e163d8f89f0a42fe507e94bf3891c73157a48d45ef6db526f9`. The probe regenerates the seven little-endian words from its pinned source contract and checks the bundled file against them. The host reference DXIL is 2,748 bytes with SHA-256 `d974eaa44e33bd58db62878ef220b0981d19eab7c44571ebfa23b702cb035387`. The app checks the input hash, calls the compiler, checks container bounds and the DXIL part, and compares the output hash with that reference. Structural validation and hash agreement do not establish GPU semantics.

## Build and test

Run **Actions → Shader Subsystem CI → Run workflow**, using the default branch and no inputs after pushing the changes. Download `shader-subsystem-ci` from the run's Artifacts section. Install the signed or sideloaded `SSDProbe-shader-diagnostic-unsigned.ipa` using your usual method. Tap **Compile synthetic GFX10 fixture** and copy the debug log. No SSD is needed.

Send the workflow URL, `shader-subsystem-ci.log`, `baremetalvi-ffi-manifest.json` and any compiler logs on failure. For a device run send the full copied log including input hash, status and elapsed time, output size and hash, reference-hash result, memory before, sampled peak/minimum headroom and after release. Include iPhone model, iOS version and installation method. Sampled peaks can miss short allocations. Simulator results do not establish physical-device behavior.

## Next gates

Apple documents `libmetalirconverter` iOS support beginning with converter 3.1 and a C API for DXIL conversion. Its documentation specifies Argument Buffers Tier 2 and iOS 17 or later for converter-built libraries. Verify the supported SDK/library delivery, linking and applicable Apple redistribution terms before integrating it. The converter is not linked here. See [Apple's converter documentation](https://developer.apple.com/metal/shader-converter/).

Next, convert the exact on-device DXIL, load the returned Metal library, bind the fixture's actual root-descriptor ABI and validate all 64 outputs for the source-defined cases. Then write and reload the converted library in the app's internal cache. Include input and metadata hashes, compiler/converter versions, options, architecture and GPU compatibility in the cache key. Record first-use and cache-hit results separately. An iPhone 17 result covers that device only.
