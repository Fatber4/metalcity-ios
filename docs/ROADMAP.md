# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 verified VCRuntime and FidelityFX attach and detach on 0.4.23. Windows verified VCRuntime140_1 in a separate 75-slot pair on 0.4.24. Validate that pair and the synthetic TLS fixture in the combined iPhone diagnostic. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The Windows shared runtime registered all seven reachable DLLs and initialized the three with complete prerequisites. Two real TLS templates were installed. Resolve the remaining XMem, Win32 storage, CRT, threading and graphics groups. Link the main executable's checked units and prepare its process state before executing its entry. [Full-title preparation](FULL_TITLE_AOT.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
