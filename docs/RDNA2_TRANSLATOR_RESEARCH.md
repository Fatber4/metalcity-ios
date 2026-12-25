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

## What this repository implements today

The current app has no RDNA2 decoder, DXIL generator, Metal converter integration, shader cache, or translated-shader dispatch. The implementation in this milestone adds structured interfaces, strict DXBC/DXIL container validation, an internal cache, a native MSL compute baseline, and CI coverage for those parts. A well-formed DXIL container is not labeled as an Xbox shader and is not reported as translated. The RDNA2 backend explicitly returns unavailable until the selected compiler is legally and technically integrated.

## Source-level findings

### BareMetalVI

- `crates/baremetal-shader` is identified by the project as the GFX10 machine-code-to-DXIL implementation.
- The architecture notes describe `baremetal_shader::ir::build`, control-flow structuring that removes EXEC from the per-lane representation, range analysis for register-relative moves, resource tracing, and DXIL emission.
- The project describes synthetic instruction/control-flow/resource tests and native Metal tests. Its shader refusal paths are diagnostics, not silent success.
- `crates/baremetal-metal` is a macOS Metal host, not an iOS backend. The project requires an Apple Silicon Mac, macOS 15+, and Metal Shader Converter tooling for its supported host workflow.
- The repository is GPL-3.0. The shader crate cannot be copied or linked into this project without an explicit distribution and license decision. Its exact upstream commit and full dependency graph were not retrievable from this restricted environment, so no revision is pinned here.
- Its GFX10 instruction coverage is the strongest candidate among the inspected repositories, but the project's own README says several hundred shaders remain refused and that translation does not prove correctness. No independent coverage claim is made here.

### VIvid

VIvid describes a native macOS host, Rust reimplementations of Windows/Xbox calls, an ahead-of-time ARM64 path, and D3D12.X shader work routed through Apple's converter. Its current tree is a useful architecture and diagnostic reference. Its host and launcher are macOS-only and its GPL-3.0 license requires review. It is not a standalone iOS shader compiler dependency.

### MetalVI

MetalVI documents a custom Metal GPU backend and shader/cache tests, but its project path includes a desktop host and macOS/Wine/Rosetta dependencies. It is a useful comparison for resource, queue, descriptor, and GPU-test design. Its root project is GPL-3.0-or-later; its `native/victorymetal` subtree has a separate LGPL-2.1-or-later notice. Neither license grants Apple platform API availability.

### Microsoft DXC

DXC compiles HLSL to DXIL and SPIR-V. It is not a GFX10 machine-code decoder. The repository uses the University of Illinois/NCSA license for LLVM-derived parts and contains third-party components with their own notices. Building the full compiler into an iOS app would add considerable size and is not needed for the selected runtime translation direction.

## Integration gates

1. Make a project license decision compatible with the candidate compiler's GPL-3.0 terms, or obtain a separately licensed implementation. Do not copy code before that decision.
2. Pin an exact upstream revision and audit every transitive crate and build script.
3. Build the isolated shader crate for macOS ARM64 and iOS ARM64. The external macOS host compiling does not prove the compiler crate is iOS-compatible.
4. Establish a legally usable synthetic GFX10 compute fixture with stage metadata and known expected semantics.
5. Demonstrate explicit unsupported-instruction reporting and DXIL validation on the host.
6. Confirm the iOS SDK exposes the required `libmetalirconverter` API and that the A19 supports the converter's generated library features.
7. Run conversion, library loading, pipeline creation, dispatch, and readback on a physical iPhone before claiming A19 support.

## References

- [BareMetalVI source and architecture](https://github.com/BareMetalVI/BareMetalVI)
- [BareMetalVI shader architecture notes](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/architecture.md)
- [BareMetalVI native shader notes and test descriptions](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/native-host-shaders.md)
- [VIvid](https://github.com/Deya012/VIvid)
- [MetalVI](https://github.com/Aoody743/MetalVI)
- [DirectX Shader Compiler](https://github.com/microsoft/DirectXShaderCompiler)
- [Apple Metal Shader Converter](https://developer.apple.com/metal/shader-converter/)
- [Apple WWDC24: Port advanced games to Apple platforms](https://developer.apple.com/videos/play/wwdc2024/10089/)
