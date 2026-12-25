# RDNA2 compiler probe

This is the first executable host-side compiler milestone. It checks out the
BareMetalVI source revision `36930a80`, installs Rust `1.98.1`, and runs the
upstream `baremetal-shader` Rust test suite with `BAREMETAL_DUMP_DXIL` set.
BareMetalVI documents that its synthetic Wave32 tests write their generated
DXIL containers to this directory. The workflow does not download title data
or use the HLSL/DXC `--demo` shader.

`tools/run_baremetalvi_shader_probe.py` treats the upstream test suite as the
compiler entry point. It fails if the test suite fails, emits no DXIL, or emits
a file that is not a bounded DXBC container with a DXIL part. Each output gets
a byte count, part list, and SHA-256 in `baremetalvi-shader-probe.json`. The
unabridged Cargo output is kept as `baremetalvi-shader-tests.log`.

## Run it

Push the changes and run **Actions → RDNA2 Compiler Probe → Run workflow**.
The workflow uses a GitHub-hosted `macos-15` runner. The result appears under
the run's **Artifacts** as `rdna2-compiler-probe`.

The workflow fetches BareMetalVI history, checks out commit prefix `36930a80`
in detached mode, and records the resolved full commit hash. Rust and Cargo
are pinned to `1.98.1`, and Cargo uses the upstream lockfile with `--locked`.

## CI result: 2026-12-25

The provided GitHub Actions artifacts record BareMetalVI commit
`36930a80903423245552408fea77ebf63c233739` and Rust/Cargo `1.98.1`. The
`baremetal-shader` suite reported **670 passed, 0 failed, 3 ignored**; the
`sweep` example reported **9 passed, 0 failed**. The probe found **31 emitted
DXIL containers**, each with the expected DXIL part and valid bounds. The
updated run reran all **20 Wave32 tests separately** and mapped all 31 outputs
to their producing tests. It included the pinned `wave32_tests.rs` source, and
the workflow source audit passed with SHA-256
`ff57b0fe57caf413f83dc6681c13e6f58f10d70ef9399f4ba9688f282b7116b8`.

This is **CI VERIFIED** for running the pinned synthetic compiler tests,
emitting structurally valid DXIL, and associating each emitted file with its
upstream test. The next candidate for source and semantics review is
`emit::wave32_tests::operations_inside_32_lanes_stay_native`, which emits
`dcaa1f6d_64.dxil` (1,736 bytes, SHA-256
`125e4437295087bc340d3313f9040eb0b6d7a7b8d9f2a7e09575d22b83cd2abe`). The
mapping does not itself establish that shader's expected output. Apple
conversion, Metal library loading, and iPhone GPU execution remain unverified.

The updated artifact contains the pinned upstream test source and per-test DXIL,
plus **122** Rust/Cargo files from the pinned `baremetal-gpu` crate. The source
export passed in CI; the upload contained 209 files and was 1,344,423 bytes.

Source review identified `native::tests::split_wave_tests::ldexp_scales_by_an_integer_power_of_two` as a compact synthetic compute value test. It builds a seven-word GFX10 instruction sequence, dispatches 64 threads, and asserts eight float32 `ldexp` results, including overflow and underflow. The test only checks lane 0 for each uniform case, so the app fixture oracle records the same expected value for each of the 64 lanes based on uniform root constants. The GPU test's Metal execution is gated on Apple's Metal Shader Converter, so its GPU assertions have not run in this CI workflow.

A local workflow-script change now appends a temporary test to the pinned checkout, calls the same BareMetalVI translation helper, and writes that exact shader's `HostShader.dxil`. It packages the raw synthetic instruction words, root-constant/dispatch metadata, the eight expected values, hashes, and an export log. This is **CONFIGURED**, not yet CI verified. The step does not run Apple's converter or claim Metal/device execution.

## What this proves

If the job succeeds, it proves that the pinned upstream synthetic shader tests
ran and that the emitted files pass structural DXIL-container checks on that
macOS runner. The current successful run also maps each emitted file to an
isolated test. The synthetic GFX10 instruction inputs are embedded in upstream
test source; the probe does not invent an Xbox container header. DXIL
structural validity alone does not establish semantic correctness for a
particular shader.

This workflow does not yet produce the app's required compute fixture with
known expected output. It does not install Apple's separately distributed
Metal Shader Converter, convert the outputs to a Metal library, or test the
iPhone. The Swift app and its ten-stage report therefore continue to show
translation blocked / device stages not run. No status is promoted by the
existence of this workflow.

## Next gate

The source audit shows that `operations_inside_32_lanes_stay_native` checks
lowering metadata (`wave_size`, barriers, and exchanges). It does not assert
per-lane output values or define a dispatch/readback contract. Its DXIL is
therefore not yet a valid Shader Lab correctness fixture. The other mapped
Wave32 tests likewise exercise lowering and emission properties; do not treat
their passing Rust assertions as GPU result validation.

Run the updated probe and inspect the new `shader-lab-fixture` artifact. Confirm
the temporary exporter test produces a DXIL container and that its fixture
manifest hashes the emitted bytes and records the exact pinned source revision.
Then adapt Shader Lab's app-side dispatch to this shader's root constants and
output root descriptor; the current affine input/output-buffer harness does not
match this shader's resource ABI. Conversion requires Apple's Metal Shader
Converter, which is not installed by the current workflow. After a conversion
path produces a Metal library, install the diagnostic IPA and compare all
64 outputs for each case on iPhone. The upstream [native host GPU
documentation](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/native-host-gpu.md)
provides context for the GPU-test path. [Apple documents](https://developer.apple.com/metal/shader-converter/)
the converter as a CLI and a C library, with library support on iOS starting
at converter 3.1; its CLI is a separate download. Verify which supported
delivery path can be used by this project, then add conversion validation. The
app fixture must remain absent until the generated shader's semantics match
the app's stated expected results.
