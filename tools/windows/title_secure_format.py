"""Prepare the pinned printf engine with checked input hooks for local tests."""

from pathlib import Path


def replace_once(text, previous, updated):
    if text.count(previous) != 1:
        raise ValueError(f"Pinned UCRT format source changed near {previous[:48]!r}")
    return text.replace(previous, updated)


def prepare_printf(upstream: Path, destination: Path):
    ucrt = upstream / "crates/baremetal-hle/src/host_posix/ucrt"
    original = (ucrt / "format.rs").read_text(encoding="utf-8")
    printf, separator, _ = original.partition("\n// scanf\n")
    if not separator:
        raise ValueError("Pinned printf engine boundary changed")
    body = printf[printf.index("#[derive(Clone, Copy, PartialEq)]\nenum Len"):]
    reader = body.index("/// Reads a string argument:")
    conversion = body.index("/// Source units")
    body = body[:reader] + body[conversion:]
    body = body.replace("args.u64()", "args.u64()?")
    body = replace_once(body, "args.f64()", "f64::from_bits(args.u64()?)")
    body = replace_once(body, "                    convert(&[unit], arg_wide, wide)",
                        "                    if !wide && arg_wide && unit > 0x7f { return None; }\n"
                        "                    convert(&[unit], arg_wide, wide)")
    body = replace_once(body,
                        "// SAFETY: the title's string.\n                        let src = unsafe { read_string(p, arg_wide, spec.prec) };",
                        "let src = args.read_string(p as u64, arg_wide, spec.prec)?;\n"
                        "                        if !wide && arg_wide && src.iter().any(|&u| u > 0x7f) { return None; }")
    body = replace_once(body,
                        "                // Disabled in the CRT (an invalid parameter): the argument is skipped.\n                args.u64()?;",
                        "                return None;")
    body = replace_once(body, "        let at = |k: usize| {",
                        "        if spec.width > MAX_FIELD || spec.prec.is_some_and(|p| p > MAX_FIELD) {\n"
                        "            return None;\n        }\n        let at = |k: usize| {")
    body = replace_once(body, "    while i < fmt.len() {", "    while i < fmt.len() && out.len() <= MAX_RESULT {")
    body = replace_once(body, "    Some(out)\n}", "    (i == fmt.len() && out.len() <= MAX_RESULT).then_some(out)\n}")
    convert = (ucrt / "convert.rs").read_text(encoding="utf-8")
    cv_start = convert.index("pub(super) fn utf8_to_utf16")
    cv_end = convert.index("\nexports!", cv_start)
    destination.write_text(
        "// From BareMetalVI-iOS host_posix/ucrt/{format,convert}.rs, GPL-3.0-or-later.\n"
        "use super::checked_printf::{Args, MAX_FIELD, MAX_RESULT};\n"
        "const PRINTF_LEGACY_WIDE_SPECIFIERS: u64 = 4;\n"
        + convert[cv_start:cv_end] + body, encoding="utf-8",
    )
