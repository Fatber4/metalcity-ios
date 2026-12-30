# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The 0.4.28 iPhone 17 diagnostic verified all eight reachable images, 659 live bindings, the Win32 and CRT SSD probe, three static TLS blocks, and attach and detach for VCRuntime140, VCRuntime140_1 and the FidelityFX loader. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The 0.4.34 runtime adds process-owned events, standard streams, C-locale services, and CRT quick-exit callbacks. Bink completed its guarded Windows startup trace. Use the DLL traces to prioritize the remaining initializer dependencies. Commercial threads still need process-wide thread-handle routing, loader serialization, and synchronized guest file and heap services. The title allocator wrappers need live ownership checks. Executable startup needs broader checked code coverage and the Direct3D device interfaces. [0.4.34 runtime results](FULL_TITLE_AOT.md#shared-events-and-guarded-dll-traces-0434)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
