# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The detailed paired report passed twice on iPhone with 8/22 primary and 7/41 dependency bindings. Verify the new HLE plan of 9/22 and 12/41 on device, then address the remaining loader, synchronization, CRT and unwind services before a separate initialization diagnostic.
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
