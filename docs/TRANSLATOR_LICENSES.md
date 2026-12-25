# Translator and tool licenses

This is an implementation-planning inventory, not legal advice. Review the exact pinned revision and all included notices before distributing a build.

| Component | Inspected license | Project action |
|---|---|---|
| BareMetalVI and `baremetal-shader` candidate | GPL-3.0 | MetalCity iOS now selects GPL-3.0-only at the project level. Before integration, pin and audit the exact commit and transitive crate licenses, preserve notices, and include corresponding source for distributed binaries as required. |
| VIvid | GPL-3.0 | Use for architecture research only at present. Review its contributor credits and exact tree before reuse. |
| MetalVI | GPL-3.0-or-later at repository root; its `native/victorymetal` subtree has a separate LGPL-2.1-or-later notice | Do not assume subtree notices cover the full compiler/host or vice versa. Keep any future reuse isolated pending a file-level audit. |
| Microsoft DXC | University of Illinois/NCSA license for LLVM-derived project code, with third-party notices and component-level licenses | Preserve notices and audit all binaries/dependencies if used. DXC is not the RDNA2 decoder. |
| Apple Metal Shader Converter and `libmetalirconverter` | Apple developer tool/SDK terms | Obtain through Apple-supported downloads/Xcode. Do not redistribute converter tooling or headers outside applicable Apple terms without checking the current agreement. |
| MetalCity iOS-owned Swift/Rust code and synthetic fixtures | GPL-3.0-only (`LICENSE`) | Keep source and distribution notices with builds; separately preserve all third-party notices and verify their terms. |

Do not treat dependency licenses as interchangeable. Cargo.lock, upstream license files, subcrate headers, Apple agreements, and third-party notices all need to be reviewed against the exact build artifacts.

## References

- [BareMetalVI license](https://github.com/BareMetalVI/BareMetalVI/blob/main/LICENSE)
- [VIvid license](https://github.com/Deya012/VIvid/blob/main/LICENSE)
- [MetalVI license and native backend notice](https://github.com/Aoody743/MetalVI)
- [DXC license and third-party notices](https://github.com/microsoft/DirectXShaderCompiler/blob/main/LICENSE.TXT)
- [Apple Metal Shader Converter](https://developer.apple.com/metal/shader-converter/)
