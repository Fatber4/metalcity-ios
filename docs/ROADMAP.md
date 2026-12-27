# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 passed the synthetic execution boundary (8/8) and reported 54/63 real bindings. Windows validated checked AMD64 frame walking and attach sequencing after a synthetic supervisor stop. Real attach requires the remaining imports, exception continuation and a bounded execution session for the paired DLLs. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The full-title Windows batch and device package preflight provide the module and dependency evidence for future runtime integration. Validate the private combined package on iPhone before enabling shared-loader registration or real attach. [Full-title preparation](FULL_TITLE_AOT.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
