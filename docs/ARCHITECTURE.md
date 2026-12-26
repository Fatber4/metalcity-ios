# Architecture

- **Windows preparation** reads AppX metadata, converts a synthetic x86-64 fixture with BareMetalVI-iOS, links an ARM64 framework and embeds it with a preparation manifest. [Windows toolchain](WINDOWS_AOT_TOOLCHAIN.md)
- **Launcher and module loading** validate the manifest, check bundle provenance and resolve signed framework entry points without JIT. The guest ABI covers fixture relocations, cross-module calls and typed imports. [Launcher](LAUNCHER.md) · [CPU AOT](BAREMETALVI_AOT.md)
- **Guest services** provide bounded guest memory, a synthetic system API bridge and named clock imports. The external-storage bridge uses a security-scoped folder, 64-bit offsets and a bounded block cache. [System bridge](XBOX_SYSTEM_API_BRIDGE.md) · [Storage](GUEST_LARGE_FILE_STREAMING.md)
- **Graphics** translates synthetic GFX10 input to DXIL, converts it to Metal on iOS, validates compute output and persists libraries in an internal cache. General graphics pipeline and resource binding support remain research. [Metal pipeline](APPLE_METAL_CONVERTER.md)

The local Windows AOT experiment has a separate output contract from prepared launch. It emits an unsigned dylib exposing upstream `rt_unit` and a private report. Prepared launch still requires its own signed framework ABI, initialization and manifest validation. [Bounded CPU AOT](REAL_TITLE_COMPATIBILITY.md#bounded-cpu-aot-on-windows)
