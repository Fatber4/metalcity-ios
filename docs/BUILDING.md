# Build and install

1. Use **Build SSD Probe** to build the generic app on GitHub Actions, or follow the [local macOS instructions](BUILDING_ON_MACOS.md).
2. For an increased-memory install test, use `MetalCity-memory-sideload.ipa` and an eligible signing profile. [Memory signing](IOS_MEMORY_SIGNING.md)
3. For Windows module preparation, use `MetalCity-generic-unsigned.ipa` from **Windows iOS Toolchain Support** or **Guest SSD I/O CI**. Package locally, then sign the nested framework and parent app. [Windows toolchain](WINDOWS_AOT_TOOLCHAIN.md)
4. For a reproducible external-storage test, use the synthetic fixture and a mounted SSD. [Prepared streaming](PREPARED_GAME_STREAMING.md)

Use **Shader Subsystem CI** for shader changes. Enable `enable_ios_converter` for the opt-in converter build. [Converter instructions](APPLE_METAL_CONVERTER.md)
