# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The 0.4.28 iPhone 17 diagnostic verified all eight reachable images, 659 live bindings, the Win32 and CRT SSD probe, three static TLS blocks, and attach and detach for VCRuntime140, VCRuntime140_1 and the FidelityFX loader. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The 0.4.29 Windows diagnostic expands CRT invalid-parameter and writable stream support. Its checked executable slice includes both allocator hook wrappers and two direct callees. Establish the hooks' indirect dispatch and startup heap prerequisites, then integrate guest thread creation and the root-signature blob interface. [0.4.29 runtime results](FULL_TITLE_AOT.md#private-crt-scratch-and-checked-allocator-preparation-0429)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
