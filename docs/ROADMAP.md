# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 9/22 primary and 12/41 dependency bindings. Validate the latest 34/63 plan with the consolidated diagnostic. The next shared work is guest lifetime management for module references, thread callbacks and CRT shutdown, followed by exception dispatch and unwind. Leave real DLL initialization disabled until the required bindings are device verified. [Runtime binding report](REAL_TITLE_COMPATIBILITY.md#runtime-binding-report)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
