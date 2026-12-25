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

## What this proves

If the job succeeds, it proves that the pinned upstream synthetic shader tests
ran and that the emitted files pass structural DXIL-container checks on that
macOS runner. The synthetic GFX10 instruction inputs are embedded in upstream
test source; the probe records that provenance and does not invent an Xbox
container header. DXIL structural validity alone does not establish semantic
correctness for a particular shader.

This workflow does not produce the app's required affine compute fixture: the
dumped test outputs have not yet been mapped to an individual source test and
known expected output. It does not install Apple's separately distributed
Metal Shader Converter, convert the outputs to a Metal library, or test the
iPhone. The Swift app and its ten-stage report therefore continue to show
translation blocked / device stages not run. No status is promoted by the
existence of this workflow.

## Next gate

After the first run, inspect the artifact filenames and upstream test source
for a small compute case whose instruction words, dispatch shape, resources,
and expected output are all explicit. Add a dedicated deterministic fixture
export from that exact test before connecting any output to Shader Lab. Then
add converter validation only when the Apple converter can be installed from
an authorized source on the runner. The app fixture must remain absent until
the generated shader's semantics match the app's stated expected results.
