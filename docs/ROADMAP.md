# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. The paired HLE report passed twice on iPhone with 54/63 bindings and zero invalid bindings. Windows verified a synthetic lifted execution boundary, and the device framework awaits an iPhone run. Complete integration of guest termination, secure CRT formatting, unwinding and exception dispatch before enabling real DLL attach. [Controlled initialization diagnostic](CONTROLLED_DLL_INITIALIZATION.md)
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
