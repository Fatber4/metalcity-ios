# Temporary Shader Lab packaged-artifact harness

This contract documents the current transitional harness only. The project target is runtime compilation on iPhone: generate DXIL on-device, convert it through `libmetalirconverter`, then store the resulting Metal library in the target iPhone's bounded internal app cache. A CI-produced `.metallib` is not the production shader path. Replace this packaged-library contract when the runtime compiler is integrated.

This folder is the app-resource location for a compiler-generated Shader Lab
fixture. The app deliberately reports translation blocked while either required
file is absent. Do not add a hand-written `.metal` shader as a substitute.

The temporary harness accepts these packaged files for controlled validation:

- `ShaderLabFixture.json`: schema version 1 provenance and expected compute
  behavior. It records compiler name/revision/version, IR name, DXIL digest,
  converter version, GFX10 input digest, entry point, element count, multiplier,
  addend, converted library digest, and `PASS` for each stage key below.
- `ShaderLabFixture.gfx10`: legally usable synthetic input bytes. The device
  harness checks them against `inputSHA256`.
- `ShaderLabFixture.dxil`: exact output bytes from the selected GFX10 compiler.
  The device harness checks them against `dxilSHA256`.
- `ShaderLabBuild.log`: provenance log for the temporary artifact bundle. The
  manifest's `buildLogSHA256` pins this log. Runtime translation will instead
  report each actual on-device stage and its artifact hash.
- `ShaderLabTranslated.metallib`: output of converting the DXIL emitted from the
  synthetic GFX10 fixture. This must not be built from MSL or HLSL directly.

The app requires these manifest fields:

```json
{
  "schemaVersion": 1,
  "compiler": "BareMetalVI/baremetal-shader",
  "compilerRevision": "full-pinned-commit-sha",
  "compilerVersion": "version-from-build-log",
  "intermediateRepresentation": "compiler IR identifier",
  "dxilSHA256": "sha256-hex",
  "buildLogSHA256": "sha256-hex",
  "converterVersion": "Apple Metal Shader Converter version",
  "inputSHA256": "sha256-hex-of-synthetic-gfx10-input",
  "shaderStage": "compute",
  "entryPoint": "shader_lab_affine",
  "elementCount": 64,
  "multiplier": 3,
  "addend": 7,
  "metalLibrarySHA256": "sha256-hex",
  "stages": {
    "rdna2_decode": "PASS",
    "ir_generation": "PASS",
    "dxil_generation": "PASS",
    "metal_conversion": "PASS"
  }
}
```

The current temporary compute entry point reads `uint` values from buffer index
0, writes `y = x * multiplier + addend` to buffer index 1, and covers
`elementCount` threads. This affine ABI is not the selected RDNA2 fixture's
root-constant/output-descriptor ABI. The runtime path must bind the translated
shader's actual resources, validate its known outputs, store the converted
library on iPhone, and confirm a later cache hit. Provenance is an audit record from CI; device execution and
correct output are separately required before reporting translation success on the tested iPhone 17. Broader device support requires separate validation for each intended newer iPhone generation.
The device hashes the bundled GFX10 input, DXIL, build log, and Metal library to
ensure the manifest refers to the same files that ship in the app. These hashes
establish artifact identity; CI's captured compiler and converter commands
establish how those artifacts were produced.
