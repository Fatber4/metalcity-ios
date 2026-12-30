# Third-party credits

- BareMetalVI provides the GFX10 shader compiler. See the pinned revision and attribution in the [compiler audit](docs/RDNA2_DEVICE_COMPILER.md).
- BareMetalVI-iOS provides the AOT recompiler used by the synthetic CPU and SSD fixtures. See the pinned revision and license in the [source audit](docs/BAREMETALVI_IOS_AUDIT.md).
- The paired diagnostics adapt the GPL-3.0-or-later BareMetalVI-iOS exception dispatcher, frame layout, and scoped continuation interface from the same pinned revision. See the [controlled initialization guide](docs/CONTROLLED_DLL_INITIALIZATION.md).
- The bounded TLS fixture and ordered module lifecycle adapt the TEB layout, TLS template handling and cleanup order from the pinned BareMetalVI-iOS loader. See the [full-title audit and startup guide](docs/FULL_TITLE_AOT.md).
- The shared startup framework also adapts the pinned BareMetalVI-iOS UCRT heap, binary stdio streams, invalid-parameter handling, on-exit tables, string and thread error behavior. The iPhoneOS build uses the signed 128-bit division builtin from Rust 1.98.1 compiler-builtins. The Rust distribution includes its notices in `share/doc/rust/COPYRIGHT-library.html`.
- The checked runtime adapts the pinned BareMetalVI-iOS UCRT format engine, the `rootser.rs` RTS0 serializer and blob methods, and the `xmem_posix.rs` memory information layout under GPL-3.0-or-later. [Runtime source comparison](docs/FULL_TITLE_AOT.md#checked-formatting-graphics-and-xmem-services-0430)
- The shared synchronization, debug output and integer and token conversion adapters also follow the GPL-3.0-or-later BareMetalVI-iOS source at the same pin. [Synchronization and CRT source comparison](docs/FULL_TITLE_AOT.md#shared-synchronization-and-crt-services-0431)
- The supervised worker and additional CRT diagnostics adapt the GPL-3.0-or-later BareMetalVI-iOS worker lifecycle, UCRT conversion and error text, and math result handling at the same pin. [Worker and CRT source comparison](docs/FULL_TITLE_AOT.md#supervised-workers-and-crt-services-0432)
- The 0.4.33 diagnostic adapts the pinned BareMetalVI-iOS FLS drain and DLL thread notification ordering. Its module reference and CRT assertion adapters apply the pinned behavior within the checked runtime. [Worker teardown and module lifetime](docs/FULL_TITLE_AOT.md#worker-teardown-and-module-lifetime-0433)
- Apple Metal Shader Converter is an optional dependency subject to Apple's terms. Obtain it from Apple. Converter binary and header redistribution and transitive license review remain open for public releases. See the [license inventory](docs/TRANSLATOR_LICENSES.md).

Project-owned code is GPL-3.0-only. Preserve upstream notices and review the exact dependencies and corresponding source obligations before distributing builds.
