# Apple Metal Shader Converter

## Two forms

Apple documents two forms with the same core conversion capability:

1. **`metal-shaderconverter` command-line tool** — a macOS build-time tool that reads DXIL and emits a Metal library (`.metallib`). This is appropriate for a reproducible macOS CI conversion job when a valid DXIL fixture exists. It is not an iOS executable and must not be bundled as an app command-line tool.
2. **`libmetalirconverter` C API** — a library interface usable from C, Objective-C, or Swift. Apple's version history lists iOS support beginning with converter 3.1. The iOS app could potentially convert DXIL in-process if the active iOS SDK exposes the API and the target device supports the emitted features. That must be verified in the generated app and on physical hardware.

Apple's docs show `IRCompilerCreate`, `IRObjectCreateFromDXIL`, compile/link, and retrieval of Metal library bytecode. The resulting library is then loaded with a Metal device API and used to create pipeline state. The converter does not decode AMD GFX10/RDNA2 instructions; an upstream frontend must generate valid DXIL first.

## Runtime shape

```text
BareMetalVI GFX10 frontend (not integrated yet)
    -> DXIL bytes
    -> libmetalirconverter (candidate iOS path)
    -> Metal library bytes
    -> MTLDevice.makeLibrary(data:)
    -> compute/render pipeline state
    -> command buffer dispatch and readback
```

For CI, the macOS command-line tool can produce the same general kind of Metal library from a synthetic DXIL fixture. That validates the converter stage for that fixture only. It does not validate GFX10 translation or iPhone execution.

## Compatibility checks

- The app currently targets iOS 17. Apple's page says converter-produced Metal libraries require Argument Buffers Tier 2 and macOS 14/iOS 17 or newer for the documented feature set.
- Availability of the C library in the selected Xcode/iOS SDK, linker settings, runtime availability, and the iPhone's Metal feature support remain to be tested.
- A19 support for a feature must be queried from `MTLDevice` at runtime where the API allows it. Do not infer the feature set from a Mac runner.
- Do not assume macOS Metal binary archives or compiled pipeline state artifacts can be reused on iPhone. Use device- and compatibility-specific cache keys and validate archive behavior on-device.

## Current status

No converter headers or binary are included. No DXIL fixture exists yet. The workflow must not silently skip conversion: until a fixture and converter installation are wired, it will report the converter stage as not implemented and will not claim a conversion result.

## References

- [Apple: Get started with Metal shader converter](https://developer.apple.com/metal/shader-converter/)
- [Apple WWDC23: Bring your game to Mac, Part 2 — Compile your shaders](https://developer.apple.com/videos/play/wwdc2023/10124/)
- [Apple WWDC24: Port advanced games to Apple platforms](https://developer.apple.com/videos/play/wwdc2024/10089/)
