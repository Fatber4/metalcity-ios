# RDNA2 translator research

Research checked on 2026-12-25. This review used repository architecture and shader/backend notes, source paths named by those notes, project test descriptions, and Apple/Microsoft primary documentation. It did not build or run any of the external projects.

## Selection

**Primary compiler candidate: BareMetalVI's `baremetal-shader` crate.** It is the only inspected candidate that directly claims and documents the required input stage: Xbox GFX10/RDNA2 machine code to DXIL. Its implementation is a Rust compiler with decode, IR construction, control-flow structuring, resource analysis, and DXIL emission stages. The public project documents synthetic translation and Metal GPU tests, plus explicit refusal paths. A refused operation must remain a failure; the project notes that translation alone does not establish semantic correctness.

Target pipeline:

```text
Xbox GFX10 code plus verified stage metadata
  -> BareMetalVI baremetal-shader (Rust)
  -> DXIL container
  -> Apple Metal Shader Converter (libmetalirconverter on iOS, if supported by the linked SDK/device)
  -> Metal library
  -> Metal pipeline and compute dispatch
```

DXC is not part of the RDNA2 decode step. It compiles HLSL source to DXIL or SPIR-V; it does not decode Xbox GFX10 instruction bytes. DXC may later help generate controlled DXIL fixtures for validating Apple's converter, but such a fixture would not prove RDNA2 translation.

## Target runtime architecture

The production goal is to compile and store shaders on iPhone, not to ship a precompiled shader library from CI. The intended path is: read the selected shader input, decode GFX10 on-device, emit DXIL, call Apple's in-process `libmetalirconverter`, load the returned Metal library, dispatch and validate it, then write the library to the target iPhone's bounded internal app cache. The cache key must include the input and metadata hashes, compiler/converter versions, options, architecture, and GPU compatibility. CI remains responsible for compiler builds, synthetic fixture generation, and host-side validation; it does not precompile production game shaders.

The app now has a narrow C ABI integration for the pinned GFX10 compute compiler and a diagnostic that generates DXIL from a synthetic input. Shader Subsystem CI verified the app build and the iPhone 17 diagnostic verified GFX10-to-DXIL for the synthetic fixture. The opt-in converter build and the physical iPhone 17 test verified translation and GPU readback for the synthetic compute fixture. A later fresh-process run confirmed persistent cache reuse. See [the compiler audit](RDNA2_DEVICE_COMPILER.md). A well-formed DXIL container alone does not establish Xbox shader compatibility.

## Source-level findings

### BareMetalVI

- `crates/baremetal-shader` is identified by the project as the GFX10 machine-code-to-DXIL implementation.
- The architecture notes describe `baremetal_shader::ir::build`, control-flow structuring that removes EXEC from the per-lane representation, range analysis for register-relative moves, resource tracing, and DXIL emission.
- The project describes synthetic instruction/control-flow/resource tests and native Metal tests. Its shader refusal paths are diagnostics, not silent success.
- `crates/baremetal-metal` is a macOS Metal host, not an iOS backend. The project requires an Apple Silicon Mac, macOS 15+, and Metal Shader Converter tooling for its supported host workflow.
- The repository is GPL-3.0. MetalCity iOS selected GPL-3.0-only. The new host probe checks out upstream commit prefix `36930a80` and records its resolved full hash, then runs the upstream synthetic `baremetal-shader` tests with `BAREMETAL_DUMP_DXIL`. This is a test harness integration only: no compiler source is linked into MetalCity iOS, and the complete dependency/license graph still needs an audit before source reuse or distribution.
- Its GFX10 instruction coverage is the strongest candidate among the inspected repositories, but the project's own README says several hundred shaders remain refused and that translation does not prove correctness. No independent coverage claim is made here.

### VIvid

VIvid describes a native macOS host, Rust reimplementations of Windows/Xbox calls, an ahead-of-time ARM64 path, and D3D12.X shader work routed through Apple's converter. Its current tree is a useful architecture and diagnostic reference. Its host and launcher are macOS-only and its GPL-3.0 license requires review. It is not a standalone iOS shader compiler dependency.

### MetalVI

MetalVI documents a custom Metal GPU backend and shader/cache tests, but its project path includes a desktop host and macOS/Wine/Rosetta dependencies. It is a useful comparison for resource, queue, descriptor, and GPU-test design. Its root project is GPL-3.0-or-later; its `native/victorymetal` subtree has a separate LGPL-2.1-or-later notice. Neither license grants Apple platform API availability.

### Microsoft DXC

DXC compiles HLSL to DXIL and SPIR-V. It is not a GFX10 machine-code decoder. The repository uses the University of Illinois/NCSA license for LLVM-derived parts and contains third-party components with their own notices. Building the full compiler into an iOS app would add considerable size and is not needed for the selected runtime translation direction.

## Integration gates

1. Use the macOS-hosted [RDNA2 Compiler Probe](../.github/workflows/rdna2-compiler-probe.yml) to run pinned synthetic compiler tests, validate DXIL, map outputs, and inspect the pinned `baremetal-gpu` value-test source.
2. CI-export the selected synthetic `ldexp` shader's input words, expected-value cases, metadata, and DXIL through the pinned BareMetalVI helper. This fixture export is CI verified.
3. Keep the production path on iPhone: build the frontend for iOS ARM64, invoke `libmetalirconverter` in-process, and persist the resulting library in the target iPhone's bounded internal app cache. The linked frontend is verified on the iPhone 17 fixture. Runtime Metal conversion and cache reuse remain open.
4. Audit every transitive crate and build script for the pinned upstream revision under the project's GPL-3.0-only license.
5. Build the isolated shader crate for macOS ARM64 and iOS ARM64. The external macOS host test does not prove compiler crate iOS compatibility.
6. Demonstrate explicit unsupported-instruction reporting and DXIL validation on the host.
7. Build the GFX10-to-DXIL compiler for iOS ARM64 and confirm the iOS SDK exposes `libmetalirconverter` with features supported by the iPhone 17 reference device and the intended later iPhone models.
8. Convert the synthetic fixture in-process on iPhone, load its library, dispatch with its real resource ABI, validate readback, and write/reload the persistent cache in the target iPhone's internal app storage.
9. Record first-use compile latency, memory growth, cache hit latency, failures, and thermal state on iPhone before claiming support on the tested iPhone 17. Broader support requires device validation for each intended newer iPhone generation.

## References

- [BareMetalVI source and architecture](https://github.com/BareMetalVI/BareMetalVI)
- [BareMetalVI shader architecture notes](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/architecture.md)
- [BareMetalVI native shader notes and test descriptions](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/native-host-shaders.md)
- [VIvid](https://github.com/Deya012/VIvid)
- [MetalVI](https://github.com/Aoody743/MetalVI)
- [DirectX Shader Compiler](https://github.com/microsoft/DirectXShaderCompiler)
- [Apple Metal Shader Converter](https://developer.apple.com/metal/shader-converter/)
- [Apple WWDC24: Port advanced games to Apple platforms](https://developer.apple.com/videos/play/wwdc2024/10089/)
