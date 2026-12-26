"""Build and package the synthetic pinned RT_MULTI diagnostic."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import aot_fixture as aot
import aot_multimodule as multi
import ios_toolchain as ios
from title_aot import Experiment, compile_and_link


FRAMEWORK = "MetalCityUpstreamRuntime"
INSTALL_NAME = f"@rpath/{FRAMEWORK}.framework/{FRAMEWORK}"
EXPORTS = (b"_metalcity_upstream_runtime_version", b"_metalcity_upstream_runtime_run")
FIXTURE = "metalcity-upstream-runtime-v1"


def oracle(twin):
    native = ctypes.WinDLL(str(twin.resolve())).game_run
    native.argtypes, native.restype = [ctypes.c_uint32], ctypes.c_uint32
    for seed in (7, 8):
        if native(seed) != 10 * seed + 97:
            raise ValueError(f"Native Windows fixture disagrees for seed {seed}")


def build(output, upstream, llvm):
    output.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "analysis.dylib"):
        (output / name).unlink(missing_ok=True)
    compiler = aot.prepare_recompiler(upstream, Path(os.environ.get("CARGO_TARGET_DIR", output / "cargo")).resolve())
    clang, _, _, _ = ios.get_toolchain(llvm)
    coff = ios.find_tool("lld-link", llvm)
    experiment = Experiment(output, 120)
    with tempfile.TemporaryDirectory(prefix="runtime-", dir=output) as temp:
        scratch = Path(temp)
        game, engine, twin = multi.generate(clang, coff, scratch)
        game_bytes, game_meta = multi.parse_module(game, dll=False)
        engine_bytes, engine_meta = multi.parse_module(engine, dll=True)
        with (output / "fixture.log").open("w", encoding="utf-8") as log:
            module, symbol, slot = game_meta["import"]
            if (module.lower(), symbol) != ("engine.dll", "engine_transform"):
                raise ValueError("Unexpected synthetic binding")
            multi.validate_import_binding(game, engine, engine_meta, slot, log)
            game_dir, game_sources = multi.lift(compiler, game, "game", game_meta, scratch, log, checked=False)
            engine_dir, engine_sources = multi.lift(compiler, engine, "engine", engine_meta, scratch, log, checked=False)
            if (game_dir / "rt.h").read_bytes() != (engine_dir / "rt.h").read_bytes():
                raise ValueError("Lifted images use different runtime headers")
        # Executing a DLL is restricted to this project's own generated native twin.
        ios.run_tool([sys.executable, "-c", "import sys; from pathlib import Path; "
                      "sys.path.insert(0, sys.argv[1]); from upstream_runtime import oracle; "
                      "oracle(Path(sys.argv[2]))", Path(__file__).resolve().parent, twin])
        (scratch / "upstream_images.h").write_text(
            multi.emit_image(game_bytes, game_meta, "game") + multi.emit_image(engine_bytes, engine_meta, "engine"),
            encoding="utf-8")
        shutil.copyfile(game_dir / "rt.h", scratch / "rt.h")
        shutil.copyfile(aot.ROOT / "SSDProbe/Sources/UpstreamRuntimeABI.h", scratch / "UpstreamRuntimeABI.h")
        host = scratch / "rt_host.c"
        host.write_bytes((game_dir / "rt_host.c").read_bytes() + b"\n" +
                         (ios.FIXTURES / "upstream_runtime_probe.c").read_bytes())
        try:
            compile_and_link(experiment, [*game_sources, *engine_sources, host], scratch, upstream, llvm, None,
                             install_name=INSTALL_NAME, exports=EXPORTS, extra_host_symbols=("_free", "_memcmp"))
        finally:
            experiment.save()
    library = output / "analysis.dylib"
    manifest = dict(fixture=FIXTURE, abiVersion=1, upstreamRevision=aot.REVISION, host="win32",
                    librarySHA256=aot.digest(library), libraryBytes=library.stat().st_size,
                    nativeExpected=[167, 177], modules=[game_meta, engine_meta])
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def package(generic, build_dir, output):
    with (build_dir / "manifest.json").open("rb") as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError("Oversized runtime diagnostic manifest")
    manifest = json.loads(raw)
    if not isinstance(manifest, dict) or any(manifest.get(key) != value for key, value in {
        "fixture": FIXTURE, "abiVersion": 1, "upstreamRevision": aot.REVISION,
        "host": "win32", "nativeExpected": [167, 177],
    }.items()):
        raise ValueError("Unexpected runtime diagnostic provenance")
    return ios.package(generic, build_dir / "analysis.dylib", output, executable_name=FRAMEWORK,
                       bundle_suffix="upstream-runtime", required_exports=EXPORTS, provenance=manifest,
                       required_app_marker=f"Frameworks/{FRAMEWORK}.framework/{FRAMEWORK}".encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    builder = sub.add_parser("build")
    builder.add_argument("output", type=Path)
    builder.add_argument("--upstream", type=Path, default=os.environ.get("METALCITY_AOT_UPSTREAM", aot.UPSTREAM))
    builder.add_argument("--llvm-bin", type=Path, default=os.environ.get("METALCITY_LLVM_BIN"))
    packager = sub.add_parser("package")
    for item in ("generic", "build_dir", "output"):
        packager.add_argument(item, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.output.resolve(), args.upstream.resolve(), args.llvm_bin)
        else:
            print(json.dumps(package(args.generic, args.build_dir, args.output), indent=2))
    except (ValueError, OSError) as error:
        parser.exit(1, f"Upstream runtime: {error}\n")


if __name__ == "__main__":
    main()
