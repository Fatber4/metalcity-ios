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
After the host-side compiler tests and fixture export, it also attempts to
build the isolated `baremetal-shader` library for the `aarch64-apple-ios`
target using the runner's iPhoneOS SDK. The artifact includes its dependency
tree, toolchain details, build log, and compiled Rust library when successful.
This target build does not link the compiler into the iOS app and does not
exercise Apple's Metal converter or an iPhone GPU.

**Milestone state: CI VERIFIED for the isolated Rust crate build.** The
[2026-12-25 run](https://github.com/Fatber4/metalcity-ios/actions/runs/51713201990)
used the macOS 15 ARM64 runner, Xcode 16.4 / iPhoneOS SDK 18.5, and Rust
1.98.1. `baremetal-shader` built in release mode for `aarch64-apple-ios` in
31.27 seconds. The exported `libbaremetal_shader.rlib` is 46,443,616 bytes
with SHA-256
`9c18d46de0caeeb2df6a6b935d1d9351a676afdc4a5139d11de7878bf595c6ae`.
This verifies target compilation only: it is an intermediate Rust library,
not an app-linked static library, and it has not executed on an iPhone.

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
conversion and GPU execution subsequently passed for the synthetic fixture on the base iPhone 17.

The updated artifact contains the pinned upstream test source and per-test DXIL,
plus **122** Rust/Cargo files from the pinned `baremetal-gpu` crate. The source
export passed in CI; the upload contained 214 files and was 1,351,394 bytes.

The temporary exporter test also passed:
`native::tests::split_wave_tests::metalcity_export_ldexp_fixture_dxil` (1 passed,
1,129 filtered). It used BareMetalVI revision
`36930a80903423245552408fea77ebf63c233739` and the same translation helper as
`ldexp_scales_by_an_integer_power_of_two`. CI emitted and container-validated
`shader-lab-fixture/ShaderLabFixture.dxil` (2,748 bytes, SHA-256
`d974eaa44e33bd58db62878ef220b0981d19eab7c44571ebfa23b702cb035387`) from the
28-byte synthetic GFX10 input (SHA-256
`e5ae48fb87de34e163d8f89f0a42fe507e94bf3891c73157a48d45ef6db526f9`). The
DXIL container includes `SFI0`, `ISG1`, `OSG1`, `PSV0`, `HASH`, and `DXIL` parts.
The fixture manifest carries eight source-defined `ldexp` cases and the
64-thread dispatch/root-constant description.

This is **CI VERIFIED** for synthetic fixture DXIL generation by the pinned
BareMetalVI helper and structural container validation. Decode and IR are
reported as completed inside that helper, without separate stage artifacts. The
upstream GPU readback oracle did not run: it requires Apple's converter. Apple
conversion, Metal library loading, iPhone dispatch, and persistent on-device
cache write/read remain unverified. This CI-generated DXIL is a synthetic test
artifact, not a production library to ship in the IPA.
## Current integration

The historical results above verify host-side synthetic compilation and the isolated iOS ARM64 Rust crate build. The current source adds a C ABI, separate device and simulator static-library build configuration, and a linked app diagnostic that compiles the bundled GFX10 input on demand.

**IMPLEMENTED** — The Rust bridge, app diagnostic and build configuration exist.

**LOCALLY VALIDATED** — Four bridge tests passed on Windows in a reduced workspace containing the pinned shader and core sources. The local fixture emitted 2,748 bytes with the same SHA-256 as the recorded CI reference. Apple builds were not run locally.

**CI VERIFIED** — Shader Subsystem CI built both static libraries, passed all 14 simulator tests including the linked compiler diagnostic, and packaged the unsigned ARM64 device IPA. [Shader Subsystem CI run](https://github.com/Fatber4/metalcity-ios/actions/runs/51789047305)

**DEVICE VERIFIED** — The iPhone 17 run took 2.52 ms to compile the synthetic GFX10 input and produced 2,748 bytes of DXIL with the expected SHA-256. The subsequent translated GPU diagnostic passed 3/3 iterations on the base iPhone 17. Cache reuse remains open.

See the [linked compiler audit and test procedure](RDNA2_DEVICE_COMPILER.md) for the input contract, ownership, next gates and handoff.
