# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The iPhone 17 verified 60/63 bindings on 0.4.21. Windows verified 63/63 on 0.4.22 and exercised both unwind APIs resuming at a live lifted landing pad. Verify ARM64 continuation on-device, guard lifted guest memory accesses, and validate CRT rollback before enabling real DLL attach. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
   The iPhone verified the original 16-module header preflight. Windows has since linked and packaged all 18 modules for inspection. Validate the complete manifest on the device and continue implementing live registration, import resolution and the guest execution boundary. [Full-title preparation](FULL_TITLE_AOT.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
