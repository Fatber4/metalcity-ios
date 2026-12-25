# Shader Lab fixture

`ShaderLabFixture.gfx10` is the only Shader Lab resource bundled by the Xcode project. It contains 28 bytes of synthetic GFX10 instructions from the pinned BareMetalVI ldexp value test. The app generates DXIL in memory when the user runs the compiler diagnostic.

The older packaged-library diagnostic remains a separate transitional harness. No DXIL or Metal library is bundled for that harness. Its presence does not establish runtime Metal conversion or GPU execution.

See [the compiler audit and handoff](../../../docs/RDNA2_DEVICE_COMPILER.md) for hashes, metadata, provenance and the next validation gates.
