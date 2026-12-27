# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 17/22 primary and 28/41 dependency bindings. Complete guest process and thread lifecycle, CRT environment and termination state, and Win64 exception dispatch. Verify the initialization preflight, then establish a supported execution bound before attempting guest DLL attach. [DLL initialization readiness](REAL_TITLE_COMPATIBILITY.md#dll-initialization-readiness)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
