# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The 0.4.27 iPhone 17 diagnostic verified all eight reachable images, 620 live bindings, three static TLS blocks, and attach and detach for VCRuntime140, VCRuntime140_1 and the FidelityFX loader. Validate the expanded binary CRT service in the next combined diagnostic. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   Expand checked executable coverage to include the allocator hooks and executable dependencies. Integrate CRT invalid-parameter and writable stream behavior, guest thread scheduling and graphics object lifetimes before widening DLL and executable startup. [Shared CRT and process services](FULL_TITLE_AOT.md#shared-crt-and-process-services-0428)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
