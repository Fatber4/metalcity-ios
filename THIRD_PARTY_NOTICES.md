# Third-party credits

- BareMetalVI provides the GFX10 shader compiler. See the pinned revision and attribution in the [compiler audit](docs/RDNA2_DEVICE_COMPILER.md).
- BareMetalVI-iOS provides the AOT recompiler used by the synthetic CPU and SSD fixtures. See the pinned revision and license in the [source audit](docs/BAREMETALVI_IOS_AUDIT.md).
- The paired diagnostics adapt the GPL-3.0-or-later BareMetalVI-iOS exception dispatcher, frame layout, and scoped continuation interface from the same pinned revision. See the [controlled initialization guide](docs/CONTROLLED_DLL_INITIALIZATION.md).
- Apple Metal Shader Converter is an optional dependency subject to Apple's terms. Obtain it from Apple. Converter binary and header redistribution and transitive license review remain open for public releases. See the [license inventory](docs/TRANSLATOR_LICENSES.md).

Project-owned code is GPL-3.0-only. Preserve upstream notices and review the exact dependencies and corresponding source obligations before distributing builds.
