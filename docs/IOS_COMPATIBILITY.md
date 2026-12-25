# iOS compatibility assessment

## Current app baseline

SSD Probe is an XcodeGen iOS app with deployment target iOS 17. The existing workflow builds an unsigned `iphoneos` app and packages it as an IPA. It uses Swift, SwiftUI, UIKit, Foundation, and Metal. It does not currently contain Rust, a shader translator, or an external compiler dependency.

## Candidate compiler

BareMetalVI's shader compiler is a Rust crate and is architecturally separable from its macOS game host. That does not establish that it compiles for `aarch64-apple-ios`: its dependency graph, build scripts, host-specific modules, and emitted DXIL options need an actual target build. The Windows/Mac game runtime, loader, system API implementations, and `baremetal-metal` host are not part of the iOS app integration proposal.

The first integration should be a no-game standalone Rust test target built for macOS ARM64 and iOS ARM64. Only after that succeeds should the crate be linked as a static library with a small C ABI. Swift should receive owned output bytes and structured diagnostics; Rust internal types should not cross the ABI.

## Metal converter and runtime

The command-line converter is a macOS build tool. It cannot run as an iOS app process. Apple documents `libmetalirconverter` as the C API and lists iOS support beginning with version 3.1. This is the project's intended on-device conversion path, but it is not verified for this project. CI should confirm the selected SDK exposes and links the API in the app target; the iPhone run must then create the converter, convert the synthetic DXIL, load the returned library, create a pipeline, dispatch with the shader's real resource ABI, validate readback, and write/reload the persistent cache in the target iPhone's internal app storage.

## Signing and dynamic code

The current ARM64 probe compiles a C function into the app executable. It tests a normal AOT-linked function after installation, not generation or loading of arbitrary executable pages. It provides no evidence about code-signing restrictions for a future dynamic translator. Avoid JIT claims until a separate, signed, game-independent experiment demonstrates the required behavior under the actual installation method.

## GPU capabilities

The runtime reports `MTLDevice.name`, Apple GPU family checks exposed by the build SDK, argument-buffer tier, relevant limits, and memory/thermal metrics. With the GitHub runner's Xcode 16.4 SDK, Apple10 cannot be queried by its named Swift enum case, so the diagnostic marks that limitation instead of assuming Apple9 is the highest device family. The current reference test device is iPhone 17. A run on it establishes behavior only for that tested device; it does not establish compatibility across newer iPhone models. Validate required Metal features and runtime behavior on each intended device generation.

## External SSD

The current storage goal is direct, in-place reads from a user-selected external SSD. Retain the document picker and security-scoped URL model, use bounded shader reads with cancellation and progress, and preserve the caller's security scope. Do not copy the full game directory into app storage in this current design. Reading files already stored on iPhone internal storage may be considered later through a separately designed source path. Container-specific extraction must wait until a real format is identified.
