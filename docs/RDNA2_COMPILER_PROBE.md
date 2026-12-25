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

The artifact contains the pinned upstream test source and per-test DXIL. The
artifact upload completed successfully (87 files, 157,870 bytes). The next
probe revision exports the pinned `baremetal-gpu` Rust sources and crate manifest
to the same artifact so the GPU value tests can be audited against this exact
compiler revision. That source export is implemented locally but is not yet CI
verified. This records compiler structural test outputs; it does not mean a
translated shader has run on Metal.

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

Next, run the updated probe and inspect the exported pinned `baremetal-gpu`
sources. Select a test that has synthetic input words, explicit resource
bindings and dispatch dimensions, and expected readback values. BareMetalVI
documents GPU value tests in `baremetal-gpu`; its [native host GPU
documentation](https://github.com/BareMetalVI/BareMetalVI/blob/main/docs/native-host-gpu.md)
describes tests that compare Metal readbacks with expected values. Confirm the
selected test exists at the pinned revision, then export its exact synthetic
fixture and oracle before connecting generated DXIL to the app harness. [Apple documents](https://developer.apple.com/metal/shader-converter/)
the converter as a CLI and a C library, with library support on iOS starting
at converter 3.1; its CLI is a separate download. Verify which supported
delivery path can be used by this project, then add conversion validation. The
app fixture must remain absent until the generated shader's semantics match
the app's stated expected results.
