# Roadmap

The [status table](../README.md#feature-status) tracks verified synthetic milestones.

1. Trace direct and transitive dependencies from the entry module. Verify API-set mappings and prioritize unresolved imports, ordinals, delay loads, TLS, relocations and exception requirements. Continue on the analyzer branch. Its parser still needs targeted checks for forwarders, ordinal exports and malformed directory bounds before consolidation. [Analyzer guide on the feature branch](https://github.com/Fatber4/metalcity-ios/blob/feature/real-title-compatibility/docs/REAL_TITLE_COMPATIBILITY.md)
2. Measure CPU lifting and shader coverage using reproducible local analysis. Expand loader and system API support based on findings.
3. Validate graphics bindings, resource lifetime and memory budgets with synthetic fixtures. Test commercial startup only as dependencies become available.
4. Evaluate support for additional iPhones, Apple Silicon Macs and Xbox One separately.
