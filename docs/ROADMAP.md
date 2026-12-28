# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 verified VCRuntime and FidelityFX attach and detach on 0.4.23. Windows verified VCRuntime140_1 in a separate 75-slot pair on 0.4.24. Validate that pair and the synthetic TLS fixture in the combined iPhone diagnostic. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The Windows shared runtime now registers all eight reachable images and installs three real static TLS templates. The main image has a bounded first thread and process state. Its checked ARM64 entry and callback roots link together with the DLLs. Complete the checked executable, integrate the remaining XMem, storage, CRT, threading, graphics and platform providers, and observe actual DLL and executable startup stages through the supervised entry path. [Shared process preflight](FULL_TITLE_AOT.md#shared-guarded-process-preflight-0426)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
