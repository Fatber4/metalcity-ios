#!/usr/bin/env python3
"""Run BareMetalVI's synthetic GFX10 compiler tests and audit dumped DXIL."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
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
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(
            command,
            cwd=compiler_dir,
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
        result = process.wait()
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

    manifest = {
        "schemaVersion": 1,
        "compiler": "BareMetalVI/baremetal-shader",
        "compilerRevision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=compiler_dir, text=True
        ).strip(),
        "compilerTestCommand": command,
        "syntheticFixtureProvenance": (
            "Instruction words are embedded in BareMetalVI baremetal-shader's "
            "synthetic Wave32 test sources; BAREMETAL_DUMP_DXIL captures outputs "
            "from those tests. No game shader data is used."
        ),
        "dxilValidation": "DXBC container bounds and DXIL part checked",
        "dxilOutputs": records,
        "metalConversion": "NOT RUN: Apple Metal Shader Converter is not installed by this workflow",
        "deviceExecution": "NOT RUN",
        "createdUTC": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "baremetalvi-shader-probe.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"[dxil_dump] PASS validated {len(records)} compiler-generated DXIL output(s)", flush=True)
    print("[metal_conversion] NOT RUN; requires Apple's separately distributed converter", flush=True)
    print("[device_execution] NOT RUN; requires a compiler-compatible fixture and iPhone", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
