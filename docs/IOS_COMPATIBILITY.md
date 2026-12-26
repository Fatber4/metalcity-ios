# iOS compatibility assessment

The initial target is newer iPhones with at least 8 GB of physical RAM. The base iPhone 17 is the primary physical test device. iOS determines available process memory dynamically. The roughly 6 GB of headroom observed on that device describes prior test conditions. Set budgets from measured process memory, Metal capabilities and workload requirements.

Future support for additional iPhones and Apple Silicon Macs would reuse portable compiler, CPU runtime, Metal and cache code where practical. Keep the document picker, app lifecycle and other platform integration in separate adapters. Establish each platform's compatibility through testing.

## Current app baseline

MetalCity iOS is an XcodeGen iOS app with deployment target iOS 17. The workflow is configured to build an unsigned `iphoneos` app and package it as an IPA. The app includes Swift, SwiftUI, UIKit, Foundation, Metal and a pinned Rust compiler adapter. CI verified the compiler linkage, and the synthetic diagnostic passed on the iPhone 17 reference device.

## Candidate compiler

BareMetalVI's isolated shader crate previously built for `aarch64-apple-ios` in CI. The new adapter builds a static library and exposes a narrow GFX10 compute entry point. CI built both platform variants. The iPhone 17 diagnostic produced hash-matching DXIL for the 28-byte synthetic fixture. The Windows/Mac game runtime, loader, system API implementations, and `baremetal-metal` host are outside this integration.

The adapter transfers owned DXIL bytes to Swift and provides a matching release function. See [the compiler audit](RDNA2_DEVICE_COMPILER.md) for the current input and verification contract.

## Metal converter and runtime

The command-line converter is a macOS build tool. The iOS C library and persistent cache passed physical iPhone tests for the synthetic GFX10-to-Metal fixture. Broader shader coverage remains to be verified. [Device cache verification](APPLE_METAL_CONVERTER.md#persistent-library-cache)

## Signing and dynamic code

The current ARM64 probe compiles a C function into the app executable. It tests a normal AOT-linked function after installation, not generation or loading of arbitrary executable pages. It provides no evidence about code-signing restrictions for a future dynamic translator. Avoid JIT claims until a separate, signed, game-independent experiment demonstrates the required behavior under the actual installation method.

The separate CPU Toolchain diagnostic loaded a Windows-built framework from a fixed app-bundle path and passed all five native calls in a standalone SideStore installation on the base iPhone 17. Future game modules require separate ABI and runtime validation. [Windows toolchain](WINDOWS_AOT_TOOLCHAIN.md)

## GPU capabilities

The runtime reports `MTLDevice.name`, Apple GPU family checks exposed by the build SDK, argument-buffer tier, relevant limits, and memory/thermal metrics. With the GitHub runner's Xcode 16.4 SDK, Apple10 cannot be queried by its named Swift enum case, so the diagnostic marks that limitation instead of assuming Apple9 is the highest device family. The current reference test device is iPhone 17. A run on it establishes behavior only for that tested device; it does not establish compatibility across newer iPhone models. Validate required Metal features and runtime behavior on each intended device generation. The target includes newer iPhones with at least 8 GB of physical RAM. Adapt caches, residency and streaming to measured process headroom and Metal capabilities on each device.

## External SSD

The current storage goal is direct, in-place reads from a user-selected external SSD. Retain the document picker and security-scoped URL model, use bounded shader reads with cancellation and progress, and preserve the caller's security scope. Do not copy the full game directory into app storage in this current design. Reading files already stored on iPhone internal storage may be considered later through a separately designed source path. Container-specific extraction must wait until a real format is identified.
