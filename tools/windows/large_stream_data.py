"""Generate or inspect the deterministic, fully written guest streaming fixture."""
import argparse
from pathlib import Path
import shutil
import time
import uuid

FILENAME = "metalcity-large-stream.bin"
DEFAULT_SIZE = (1 << 32) + (16 << 20)
MIN_SIZE = (1 << 32) + 4096
PATTERNS = tuple(bytes((i * 13 + phase + 7) & 255 for i in range(256)) * 16 for phase in range(256))


def expected(offset, length):
    return bytes((p * 13 + (p >> 12) * 29 + (p >> 32) * 71 + 7) & 255
                 for p in range(offset, offset + length))


def generate(directory, size):
    if not MIN_SIZE <= size <= (1 << 63) - 2052 or size % 4:
        raise ValueError(f"Size must be a multiple of four and at least {MIN_SIZE} bytes")
    output = directory / FILENAME
    if output.exists():
        raise FileExistsError(output)
    if shutil.disk_usage(directory).free < size:
        raise OSError(f"Need at least {size} bytes of free space")
    pending = directory / f".{FILENAME}.{uuid.uuid4().hex}.partial"
    print(f"Writing {size} bytes to {directory}", flush=True)
    try:
        with pending.open("xb", buffering=1 << 20) as stream:
            last_report = time.monotonic()
            for offset in range(0, size, 4096):
                phase = ((offset >> 12) * 29 + (offset >> 32) * 71) & 255
                stream.write(PATTERNS[phase][:min(4096, size - offset)])
                if offset % (16 << 20) == 0 and time.monotonic() - last_report >= 2:
                    print(f"{offset / size:.1%} written", flush=True)
                    last_report = time.monotonic()
        # Windows rename refuses an existing target. Generation is a Windows command.
        pending.rename(output)
    finally:
        pending.unlink(missing_ok=True)
    print(f"{output}  {size} bytes", flush=True)


if __name__ == "__main__":
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path.cwd())
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--offset", type=int)
    parser.add_argument("--length", type=int, default=16)
    args = parser.parse_args()
    if args.offset is not None:
        if args.offset < 0 or not 0 <= args.length <= 4096:
            parser.error("Provide a nonnegative offset and a length between 0 and 4096")
        print(expected(args.offset, args.length).hex())
    elif os.name == "nt":
        generate(args.output_dir, args.size)
    else:
        parser.error("File generation is supported on Windows")
