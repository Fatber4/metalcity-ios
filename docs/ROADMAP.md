# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 verified VCRuntime and FidelityFX attach and detach on 0.4.23. Windows verified VCRuntime140_1 in a separate 75-slot pair on 0.4.24. Validate that pair and the synthetic TLS fixture in the combined iPhone diagnostic. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The Windows shared runtime registers all eight reachable images, installs three static TLS templates and binds 620 ordinary imports. The read-only SSD service and default CPU XMem heap cover a subset of startup imports. Expand checked executable coverage to include the allocator hooks and executable dependencies. Integrate the remaining CRT streams, thread scheduling and platform services before widening DLL and executable startup. [Shared startup services](FULL_TITLE_AOT.md#shared-startup-services-0427)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
