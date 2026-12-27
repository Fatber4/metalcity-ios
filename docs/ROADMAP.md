# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 passed the 0.4.18 synthetic execution boundary (8/8) and reported 54/63 real bindings. Windows now exercises a guest trap across two lifted images and checks unwind lookups against registered image and stack ranges. Real attach requires the remaining imports, checked exception continuation and a bounded execution session for the paired DLLs. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   Finish the optimized main EXE build and validate the consolidated inspection package. The iPhone verified the original 16-module header preflight and Windows subsequently linked the graphics core. Live registration of the full module set remains pending. [Full-title preparation](FULL_TITLE_AOT.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
