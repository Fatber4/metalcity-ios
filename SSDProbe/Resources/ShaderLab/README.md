# Shader Lab fixture bundle contract

This folder is the app-resource location for a compiler-generated Shader Lab
fixture. The app deliberately reports translation blocked while either required
file is absent. Do not add a hand-written `.metal` shader as a substitute.

Required files, emitted by the selected GFX10 compiler and Apple Metal Shader
Converter build pipeline:

- `ShaderLabFixture.json`: schema version 1 provenance and expected compute
  behavior. It records compiler name/revision/version, IR name, DXIL digest,
  converter version, GFX10 input digest, entry point, element count, multiplier,
  addend, converted library digest, and `PASS` for each stage key below.
- `ShaderLabFixture.gfx10`: legally usable synthetic input bytes. The device
  harness checks them against `inputSHA256`.
- `ShaderLabFixture.dxil`: exact output bytes from the selected GFX10 compiler.
  The device harness checks them against `dxilSHA256`.
- `ShaderLabBuild.log`: unabridged stage log from the CI translation job. It
  must contain `compiler_revision=<full-40-hex-commit>` and the four records
  `[rdna2_decode] PASS`, `[ir_generation] PASS`, `[dxil_generation] PASS`, and
  `[metal_conversion] PASS`, plus `input_sha256=<hex>`, `dxil_sha256=<hex>`,
  `metallib_sha256=<hex>`, and `converter_version=<version>` matching the
  manifest. The manifest's `buildLogSHA256` pins this log.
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

The generated compute entry point must read `uint` values from buffer index 0,
write `y = x * multiplier + addend` to buffer index 1, and cover `elementCount`
threads. The on-device test loads this exact library, validates all values,
writes it to the versioned persistent cache, then reloads and validates the
cached library. Provenance is an audit record from CI; device execution and
correct output are separately required before reporting A19 translation success.
The device hashes the bundled GFX10 input, DXIL, build log, and Metal library to
ensure the manifest refers to the same files that ship in the app. These hashes
establish artifact identity; CI's captured compiler and converter commands
establish how those artifacts were produced.
