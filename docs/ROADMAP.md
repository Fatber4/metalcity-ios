# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 15/22 primary and 19/41 dependency bindings. Validate the 45/63 local plan with the consolidated diagnostic. The remaining work is guest process and thread lifecycle, CRT environment and termination state, and the Win64 exception dispatcher. Leave real DLL initialization disabled until the required bindings are device verified. [Final system import integration](REAL_TITLE_COMPATIBILITY.md#final-system-import-integration)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
