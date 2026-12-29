# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The 0.4.28 iPhone 17 diagnostic verified all eight reachable images, 659 live bindings, the Win32 and CRT SSD probe, three static TLS blocks, and attach and detach for VCRuntime140, VCRuntime140_1 and the FidelityFX loader. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The 0.4.32 Windows runtime exercises supervised workers through lifted Win64 calls and extends CRT conversion and math. Integrate the worker ownership model with process-wide handles, FLS cleanup, DLL lifecycle notifications and the remaining MSVCP140 services to make XboxBvhBuilder eligible for attach. Verify both title allocator callback targets and heap startup for Bink2Scarlett. The executable still needs checked startup coverage and the Direct3D device interfaces. [0.4.32 runtime results](FULL_TITLE_AOT.md#supervised-workers-and-crt-services-0432)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
