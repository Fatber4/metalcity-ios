#!/usr/bin/env python3
"""Run BareMetalVI's synthetic GFX10 compiler tests and audit dumped DXIL."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from datetime import datetime, timezone


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_dxbc(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    if len(data) < 32 or data[:4] != b"DXBC":
        raise ValueError(f"not a DXBC/DXIL container: {path}")
    total_size, part_count = struct.unpack_from("<II", data, 24)
    if total_size != len(data) or part_count > 4096:
        raise ValueError(f"invalid container size or part count: {path}")
    table_end = 32 + part_count * 4
    if table_end > len(data):
        raise ValueError(f"truncated part-offset table: {path}")
    parts: list[str] = []
    for index in range(part_count):
        offset = struct.unpack_from("<I", data, 32 + index * 4)[0]
        if offset + 8 > len(data):
            raise ValueError(f"part {index} header outside container: {path}")
        fourcc = data[offset : offset + 4].decode("ascii", errors="replace")
        size = struct.unpack_from("<I", data, offset + 4)[0]
        if offset + 8 + size > len(data):
            raise ValueError(f"part {fourcc!r} outside container: {path}")
        parts.append(fourcc)
    if "DXIL" not in parts:
        raise ValueError(f"DXBC container has no DXIL part: {path}")
    return {"bytes": len(data), "parts": parts, "sha256": sha256(path)}


def run_logged(command: list[str], cwd: Path, env: dict[str, str], log_path: Path) -> int:
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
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
        return process.wait()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    compiler_dir = args.compiler_dir.resolve()
    output_dir = args.output_dir.resolve()
    dump_dir = output_dir / "baremetalvi-dumped-dxil"
    dump_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "baremetalvi-shader-tests.log"
    output_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["BAREMETAL_DUMP_DXIL"] = str(dump_dir)
    command = ["cargo", "test", "--locked", "-p", "baremetal-shader", "--", "--nocapture"]
    print("[compiler_test] RUN " + " ".join(command), flush=True)
    print(f"[compiler_test] BAREMETAL_DUMP_DXIL={dump_dir}", flush=True)
    result = run_logged(command, compiler_dir, env, log_path)
    if result:
        print(f"[compiler_test] FAIL exit={result}", flush=True)
        return result
    print("[compiler_test] PASS upstream synthetic shader test suite", flush=True)

    files = sorted(path for path in dump_dir.rglob("*") if path.is_file())
    if not files:
        print("[dxil_dump] FAIL no DXIL output was emitted by compiler tests", flush=True)
        return 2
    records = []
    try:
        for path in files:
            details = validate_dxbc(path)
            record = {"path": path.relative_to(output_dir).as_posix(), **details}
            records.append(record)
            print(
                f"[dxil_validation] PASS {record['path']} bytes={record['bytes']} "
                f"parts={','.join(record['parts'])} sha256={record['sha256']}",
                flush=True,
            )
    except (OSError, ValueError, struct.error) as error:
        print(f"[dxil_validation] FAIL {error}", flush=True)
        return 3

    list_command = [
        "cargo", "test", "--locked", "-p", "baremetal-shader", "--lib",
        "emit::wave32_tests::", "--", "--list",
    ]
    listed = subprocess.run(
        list_command,
        cwd=compiler_dir,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    list_log = output_dir / "baremetalvi-wave32-test-list.log"
    list_log.write_text(listed.stdout, encoding="utf-8")
    print(listed.stdout, end="", flush=True)
    if listed.returncode:
        print(f"[test_mapping] FAIL list command exit={listed.returncode}", flush=True)
        return listed.returncode
    test_names = re.findall(r"^(emit::wave32_tests::\S+): test$", listed.stdout, re.MULTILINE)
    if not test_names:
        print("[test_mapping] FAIL no Wave32 unit tests were listed", flush=True)
        return 4

    mapped_tests = []
    mapped_shas: set[str] = set()
    for test_name in test_names:
        safe_name = test_name.replace("::", "__")
        test_dir = output_dir / "isolated-tests" / safe_name
        test_dump = test_dir / "dxil"
        test_dump.mkdir(parents=True, exist_ok=True)
        test_env = env.copy()
        test_env["BAREMETAL_DUMP_DXIL"] = str(test_dump)
        test_command = [
            "cargo", "test", "--locked", "-p", "baremetal-shader", "--lib",
            test_name, "--", "--exact", "--nocapture",
        ]
        print(f"[test_mapping] RUN {test_name}", flush=True)
        test_log = test_dir / "test.log"
        test_result = run_logged(test_command, compiler_dir, test_env, test_log)
        if test_result:
            print(f"[test_mapping] FAIL {test_name} exit={test_result}", flush=True)
            return test_result
        result_match = re.search(
            r"test result: ok\.\s+(\d+) passed;\s+(\d+) failed;\s+(\d+) ignored;",
            test_log.read_text(encoding="utf-8"),
        )
        if result_match is None or sum(map(int, result_match.groups())) != 1:
            print(f"[test_mapping] FAIL exact-test result not confirmed: {test_name}", flush=True)
            return 5
        test_outputs = []
        for path in sorted(p for p in test_dump.rglob("*") if p.is_file()):
            try:
                details = validate_dxbc(path)
            except (OSError, ValueError, struct.error) as error:
                print(f"[test_mapping] FAIL {test_name}: {error}", flush=True)
                return 3
            mapped_shas.add(str(details["sha256"]))
            test_outputs.append({
                "path": path.relative_to(output_dir).as_posix(),
                **details,
            })
        mapped_tests.append({"test": test_name, "outputs": test_outputs})
        print(f"[test_mapping] PASS {test_name}: {len(test_outputs)} DXIL output(s)", flush=True)

    aggregate_shas = {str(record["sha256"]) for record in records}
    missing_mappings = aggregate_shas - mapped_shas
    if missing_mappings:
        print(
            f"[test_mapping] FAIL {len(missing_mappings)} aggregate DXIL output(s) "
            "were not reproduced by an isolated Wave32 test",
            flush=True,
        )
        return 6
    print(f"[test_mapping] PASS mapped outputs through {len(mapped_tests)} isolated tests", flush=True)

    source_candidates = sorted(
        (compiler_dir / "crates" / "baremetal-shader" / "src").rglob("wave32_tests.rs")
    )
    if len(source_candidates) != 1:
        print(
            f"[source_audit] FAIL expected one upstream wave32_tests.rs, found {len(source_candidates)}",
            flush=True,
        )
        return 7
    source_path = source_candidates[0]
    source_artifact = output_dir / "BareMetalVI-wave32_tests.rs"
    shutil.copyfile(source_path, source_artifact)
    source_sha = sha256(source_artifact)
    print(
        f"[source_audit] PASS {source_path.relative_to(compiler_dir).as_posix()} "
        f"sha256={source_sha}",
        flush=True,
    )

    # Include the exact pinned GPU crate sources so a later fixture can be
    # selected from an existing value-checked Metal test, rather than inventing
    # a DXIL shader based on lowering-only unit tests.
    gpu_crate = compiler_dir / "crates" / "baremetal-gpu"
    gpu_source_files = [gpu_crate / "Cargo.toml"]
    for source_root in (gpu_crate / "src", gpu_crate / "tests"):
        if source_root.exists():
            gpu_source_files.extend(sorted(source_root.rglob("*.rs")))
    gpu_source_files = [path for path in gpu_source_files if path.is_file()]
    if not gpu_source_files or not (gpu_crate / "Cargo.toml").is_file():
        print("[gpu_source_audit] FAIL pinned baremetal-gpu sources not found", flush=True)
        return 8
    gpu_source_records = []
    gpu_artifact_root = output_dir / "baremetal-gpu-source"
    for path in gpu_source_files:
        relative = path.relative_to(gpu_crate)
        destination = gpu_artifact_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        record = {
            "upstreamPath": path.relative_to(compiler_dir).as_posix(),
            "artifactPath": destination.relative_to(output_dir).as_posix(),
            "bytes": destination.stat().st_size,
            "sha256": sha256(destination),
        }
        gpu_source_records.append(record)
    print(
        f"[gpu_source_audit] PASS exported {len(gpu_source_records)} pinned Rust/Cargo source files",
        flush=True,
    )

    manifest = {
        "schemaVersion": 1,
        "compiler": "BareMetalVI/baremetal-shader",
        "compilerRevision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=compiler_dir, text=True
        ).strip(),
        "compilerTestCommand": command,
        "wave32TestSource": {
            "upstreamPath": source_path.relative_to(compiler_dir).as_posix(),
            "artifactPath": source_artifact.name,
            "sha256": source_sha,
        },
        "nativeGpuSource": {
            "cratePath": "crates/baremetal-gpu",
            "files": gpu_source_records,
            "purpose": "Review pinned GPU value tests and their explicit readback assertions before selecting a fixture",
        },
        "syntheticFixtureProvenance": (
            "Instruction words are embedded in BareMetalVI baremetal-shader's "
            "synthetic Wave32 test sources; BAREMETAL_DUMP_DXIL captures outputs "
            "from those tests. No game shader data is used."
        ),
        "dxilValidation": "DXBC container bounds and DXIL part checked",
        "dxilOutputs": records,
        "isolatedWave32Tests": mapped_tests,
        "metalConversion": "NOT RUN: Apple Metal Shader Converter is not installed by this workflow",
        "deviceExecution": "NOT RUN",
        "createdUTC": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "baremetalvi-shader-probe.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"[dxil_dump] PASS validated {len(records)} compiler-generated DXIL output(s)", flush=True)
    print("[gpu_value_test] NOT RUN; pinned GPU source exported for fixture selection", flush=True)
    print("[metal_conversion] NOT RUN; requires Apple's separately distributed converter", flush=True)
    print("[device_execution] NOT RUN; requires a compiler-compatible fixture and iPhone", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
