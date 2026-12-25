# Translator comparison

| Project/component | Input and output | Reusable compiler work | Metal/iOS fit | Main blockers | License note |
|---|---|---|---|---|---|
| BareMetalVI `baremetal-shader` | Xbox GFX10 machine code plus metadata to DXIL | Best inspected RDNA2 decoder/lowering pipeline; explicit refusal diagnostics and synthetic tests | Rust crate is the plausible compiler boundary; its surrounding `baremetal-metal` host is macOS-specific. iOS build is unverified. | GPL decision, exact revision/dependency audit, no iOS build proof, input metadata/container integration | GPL-3.0 repository |
| VIvid | Xbox shader path through DXIL to Apple converter, inside a native macOS runtime | Useful system/API, shader-cache, diagnostics and native-host architecture references | macOS-only host; not a drop-in iOS library | GPL and large platform-specific runtime; no iOS target | GPL-3.0 |
| MetalVI | RDNA2 shader path within its Xbox/D3D12.X graphics host | Useful custom Metal backend, resource and GPU test patterns | Current host is desktop macOS; iPhone is not a supported target | Desktop host and license boundary; compiler/runtime coupling | GPL-3.0-or-later; `native/victorymetal` has a separate LGPL-2.1-or-later notice |
| Microsoft DXC | HLSL source to DXIL or SPIR-V | Mature source-language compiler; useful for DXIL fixtures and validation | Can be built on Apple platforms, but full runtime inclusion is unnecessary for this milestone | Does not decode Xbox RDNA2 machine code; size and transitive dependencies | University of Illinois/NCSA plus third-party notices |
| Apple Metal Shader Converter CLI | DXIL to Metal library | Apple-provided host comparison and CI tool | Not the production iOS runtime path | Requires Apple tooling; cannot replace GFX10-to-DXIL frontend | Apple-provided tool under Apple's terms |
| Apple `libmetalirconverter` | DXIL bytes to Metal library bytes through C API | Intended in-process iPhone shader-conversion backend | Apple lists iOS support starting with converter 3.1; SDK linking, deployment, device features, distribution, runtime cost, and cache behavior remain unverified | No RDNA2 decoding; does not replace the GFX10 frontend | Apple SDK/tool terms |

## Decision

Use BareMetalVI's `baremetal-shader` as the primary compiler candidate and Apple's in-process converter API as the iPhone backend candidate. Do not add DXC as a competing GFX10 frontend. Compile and cache shaders on iPhone; use GitHub Actions for source builds and synthetic fixtures. Keep the candidate isolated behind `ShaderTranslationBackend`; the current app reports the backend unavailable until its license, pinned source revision, iOS compilation, runtime conversion, and on-device cache gates are closed.

## Claims intentionally not made

- No inspected project provides a ready-made iOS runtime.
- No repository's shader percentage is treated as an independent instruction-coverage measurement.
- A compiler returning DXIL is not proof the shader is semantically correct.
- A macOS converter run is not proof the generated library loads or runs on the iPhone 17 reference device or later iPhone models.
