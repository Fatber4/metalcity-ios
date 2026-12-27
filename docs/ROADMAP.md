# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 48/63 bindings. Windows prepared 49/63 and verified synthetic attach rollback, a subprocess deadline and invalid dispatch containment. Complete the remaining system services and establish an in-process execution bound before attempting real guest DLL attach. [Controlled initialization](REAL_TITLE_COMPATIBILITY.md#controlled-initialization-and-launcher-budget)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
