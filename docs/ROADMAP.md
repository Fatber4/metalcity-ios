# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 9/22 primary and 12/41 dependency bindings. Verify the 25/63 binding plan for shared list and string services. Add guest module lookup and lifetime management next, followed by thread and CRT services, then exception handling. Leave real DLL initialization disabled until the required bindings are device verified. [Shared system services](REAL_TITLE_COMPATIBILITY.md#shared-system-services)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
