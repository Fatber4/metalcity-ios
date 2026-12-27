"""Build the checked runtime helpers from the pinned BareMetalVI-iOS source."""

import json

from title_secure_format import prepare_printf
import ios_toolchain as ios


RUST_VERSION = "+1.98.1"


def build_runtime_archive(experiment, scratch, upstream, *, windows=False):
    seh = upstream / "crates/baremetal-loader/src/native/seh"
    prepare_printf(upstream, scratch / "printf_engine.rs")
    modules = {
        "context": seh / "context.rs",
        "unwind": seh / "unwind.rs",
        "checked_unwind": ios.FIXTURES / "title_checked_unwind.rs",
        "checked_printf": ios.FIXTURES / "title_checked_printf.rs",
        "checked_runtime": ios.FIXTURES / "title_checked_runtime.rs",
        "checked_alloc": ios.FIXTURES / "title_checked_alloc.rs",
    }
    for name in ("context", "unwind", "checked_unwind", "checked_printf", "checked_runtime", "printf_engine"):
        path = modules.get(name, scratch / "printf_engine.rs")
        body = path.read_text(encoding="utf-8").replace("std::", "core::")
        if name == "unwind":
            # The C session supplies its own registry. Keep the upstream
            # computation without its global function-table mutex.
            body = body.replace("use core::sync::{Mutex, MutexGuard};", "")
            body = body[:body.index("struct Table {")] + body[body.index("/// What unwinding one frame found."):]
        imports = {
            "unwind": "use alloc::vec::Vec;",
            "checked_unwind": "use alloc::vec::Vec;",
            "checked_printf": "use alloc::vec::Vec;",
            "printf_engine": "use alloc::{format, vec, vec::Vec, string::{String, ToString}};",
        }
        # Convert leading module documentation before inserting imports.
        body = body.replace("//!", "//")
        destination = scratch / f"native_{name}.rs"
        destination.write_text(imports.get(name, "") + "\n" + body, encoding="utf-8")
        modules[name] = destination
    source = scratch / "title_checked_runtime_lib.rs"
    source.write_text(
        "#![no_std]\n#![allow(dead_code, unused_imports)]\nextern crate alloc;\n" + "".join(
            f"#[path = {json.dumps(path.as_posix())}] mod {name};\n"
            for name, path in modules.items()
        ), encoding="utf-8",
    )
    archive = scratch / ("title_checked_runtime.lib" if windows else "libtitle_checked_runtime.a")
    target = "x86_64-pc-windows-msvc" if windows else "aarch64-apple-ios"
    experiment.command("compile", f"compile-checked-runtime-{target}", [
        "rustc", RUST_VERSION, "--edition=2024", "--crate-type=staticlib",
        f"--target={target}", "-C", "panic=abort", "-C", "opt-level=z",
        "-C", "codegen-units=1", "-C", "lto=fat", source, "-o", archive,
    ])
    return archive
