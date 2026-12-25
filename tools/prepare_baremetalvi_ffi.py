#!/usr/bin/env python3
"""Apply MetalCity's reviewed FFI shim and build the pinned compiler for iOS."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys


PINNED_REVISION = "36930a80903423245552408fea77ebf63c233739"
TARGETS = {
    "aarch64-apple-ios": "iphoneos",
    "aarch64-apple-ios-sim": "iphonesimulator",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_logged(command: list[str], cwd: Path, log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print("[run] " + " ".join(command), flush=True)
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="")
            log.write(line)
        result = process.wait()
    if result:
        raise RuntimeError(f"command failed with exit {result}; see {log_path}")


def ensure_staticlib(crate_manifest: Path) -> None:
    text = crate_manifest.read_text(encoding="utf-8")
    match = re.search(r"(?m)^\[lib\]\s*$", text)
    wanted = 'crate-type = ["rlib", "staticlib"]'
    if match is None:
        text = text.rstrip() + "\n\n[lib]\n" + wanted + "\n"
    else:
        next_table = re.search(r"(?m)^\[", text[match.end() :])
        block_end = match.end() + next_table.start() if next_table else len(text)
        block = text[match.end() : block_end]
        crate_type = re.search(r"(?m)^crate-type\s*=.*$", block)
        if crate_type:
            text = text[: match.end()] + block[: crate_type.start()] + wanted + block[crate_type.end() :] + text[block_end:]
        else:
            text = text[: match.end()] + "\n" + wanted + text[match.end() :]
    crate_manifest.write_text(text, encoding="utf-8", newline="\n")


def prepare_source(compiler_dir: Path, project_root: Path) -> str:
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=compiler_dir, text=True
    ).strip()
    if revision != PINNED_REVISION:
        raise RuntimeError(f"expected BareMetalVI {PINNED_REVISION}, found {revision}")

    crate_dir = compiler_dir / "crates" / "baremetal-shader"
    crate_manifest = crate_dir / "Cargo.toml"
    lib_source = crate_dir / "src" / "lib.rs"
    ffi_source = project_root / "tools" / "baremetalvi_ffi" / "metalcity_ffi.rs"
    if not crate_manifest.is_file() or not lib_source.is_file() or not ffi_source.is_file():
        raise RuntimeError("pinned baremetal-shader crate or MetalCity FFI source is missing")

    ensure_staticlib(crate_manifest)
    upstream_ffi = crate_dir / "src" / "metalcity_ffi.rs"
    shutil.copyfile(ffi_source, upstream_ffi)
    source_text = lib_source.read_text(encoding="utf-8")
    module_line = "pub mod metalcity_ffi;"
    if module_line not in source_text:
        lib_source.write_text(source_text.rstrip() + "\n\n" + module_line + "\n", encoding="utf-8", newline="\n")
    return revision


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--targets", nargs="+", choices=sorted(TARGETS), default=list(TARGETS))
    args = parser.parse_args()

    compiler_dir = args.compiler_dir.resolve()
    project_root = Path(__file__).resolve().parents[1]
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        revision = prepare_source(compiler_dir, project_root)
        environment_path = output_dir / "baremetalvi-ffi-environment.log"
        environment = [
            f"compiler_revision={revision}",
            f"host={platform.platform()}",
            subprocess.check_output(["rustc", "--version", "--verbose"], text=True).strip(),
            subprocess.check_output(["cargo", "--version"], text=True).strip(),
        ]
        for sdk in ("iphoneos", "iphonesimulator"):
            result = subprocess.run(
                ["xcrun", "--sdk", sdk, "--show-sdk-version"],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                check=False,
            )
            environment.append(f"{sdk}_sdk={result.stdout.strip() if result.returncode == 0 else 'unavailable'}")
        environment_path.write_text("\n".join(environment) + "\n", encoding="utf-8")
        print("\n".join(environment), flush=True)

        run_logged(
            [
                "cargo", "tree", "--locked", "--no-dedupe", "-p", "baremetal-shader",
                "--manifest-path", str(compiler_dir / "Cargo.toml"),
            ],
            compiler_dir,
            output_dir / "baremetalvi-ffi-dependencies.log",
        )
        run_logged(
            [
                "cargo", "test", "--locked", "-p", "baremetal-shader", "--lib",
                "metalcity_ffi::tests::", "--", "--nocapture",
            ],
            compiler_dir,
            output_dir / "baremetalvi-ffi-tests.log",
        )

        libraries = []
        for target in args.targets:
            run_logged(
                [
                    "cargo", "build", "--locked", "--release", "-p", "baremetal-shader",
                    "--target", target, "--lib",
                    "--manifest-path", str(compiler_dir / "Cargo.toml"),
                ],
                compiler_dir,
                output_dir / f"baremetalvi-ffi-build-{target}.log",
            )
            built = compiler_dir / "target" / target / "release" / "libbaremetal_shader.a"
            if not built.is_file() or built.stat().st_size == 0:
                raise RuntimeError(f"Cargo completed without the expected static library for {target}")
            platform_dir = output_dir / TARGETS[target]
            platform_dir.mkdir(parents=True, exist_ok=True)
            copied = platform_dir / "libbaremetal_shader.a"
            shutil.copyfile(built, copied)
            record = {
                "rustTarget": target,
                "xcodePlatform": TARGETS[target],
                "path": copied.relative_to(output_dir).as_posix(),
                "bytes": copied.stat().st_size,
                "sha256": sha256(copied),
            }
            libraries.append(record)
            print(
                f"[staticlib] PASS target={target} bytes={record['bytes']} sha256={record['sha256']}",
                flush=True,
            )

        manifest = {
            "schemaVersion": 1,
            "compiler": "BareMetalVI/baremetal-shader",
            "compilerRevision": revision,
            "rustVersion": subprocess.check_output(["rustc", "--version"], text=True).strip(),
            "ffiTests": "PASS",
            "libraries": libraries,
            "metalConversion": "NOT RUN",
            "deviceExecution": "NOT RUN",
        }
        (output_dir / "baremetalvi-ffi-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"[baremetalvi_ffi] FAIL {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
