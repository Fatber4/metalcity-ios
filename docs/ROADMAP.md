# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Use the static dependency graph and bounded Windows AOT experiment to prioritize runtime work. Synthetic CI passed for the resolver. One local dependency lifted and linked successfully on Windows. [Compatibility guide](REAL_TITLE_COMPATIBILITY.md)
2. Verify the paired ARM64 units on iPhone, including six planned primary bindings and three planned dependency bindings. Use the private report to prioritize the remaining providers. Proceed to a separate initialization diagnostic after validating guest memory, stack, thread state, dependency order, CRT lifetime and unwind behavior.
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
