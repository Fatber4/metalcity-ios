# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 passed the 0.4.20 synthetic execution boundary (9/9) and reported 54/63 real bindings. Windows prepared 60/63 slots for 0.4.21. Complete guest exception dispatch and checked continuation for the remaining three slots, then verify the paired execution session before enabling real attach. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The iPhone verified the original 16-module header preflight. Windows has since linked and packaged all 18 modules for inspection. Validate the complete manifest on the device and continue implementing live registration, import resolution and the guest execution boundary. [Full-title preparation](FULL_TITLE_AOT.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
