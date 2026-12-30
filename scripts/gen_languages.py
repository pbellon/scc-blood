#!/usr/bin/env python3
"""Deterministic code generator: ref/scc/languages.json (+ languages_extra.json) -> src/languages_data.blood.

Packs all compiled-in language definitions (all 20 schema fields) into compact, zero-alloc
`.rodata` tables with O(log N) name lookup and O(1) lazy per-language decoding.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
from typing import Any

EXPECTED_KEYS = frozenset(
    {
        "caseinsensitive",
        "closerescapes",
        "codetokens",
        "commentisword",
        "complexitychecks",
        "complexitychecks_postfix",
        "complexitychecks_postfix_excludes",
        "doubledquote",
        "escape",
        "extensionFile",
        "extensions",
        "filenames",
        "heredoc",
        "heuristics",
        "keywords",
        "line_comment",
        "linesplice",
        "multi_line",
        "nestedmultiline",
        "quotes",
        "shebangs",
    }
)

EXPECTED_QUOTE_KEYS = frozenset({"start", "end", "ignoreEscape", "docString", "delimited"})
EXPECTED_HEURISTIC_KEYS = frozenset({"pattern", "literals", "anchored"})


def blood_escape_str(s: str) -> str:
    """Escape a Python string for a Blood `"..."` string literal (`$` -> `$$`)."""
    out: list[str] = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "$":
            out.append("$$")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def blood_escape_bytes(raw: bytes) -> str:
    """Escape raw bytes as a Blood `b"..."` byte array literal (no `$` interpolation)."""
    out: list[str] = ['b"']
    for b in raw:
        if b == 0x5C:  # backslash
            out.append("\\\\")
        elif b == 0x22:  # double quote
            out.append('\\"')
        elif b == 0x0A:
            out.append("\\n")
        elif b == 0x0D:
            out.append("\\r")
        elif b == 0x09:
            out.append("\\t")
        elif 0x20 <= b <= 0x7E:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02x}")
    out.append('"')
    return "".join(out)


def format_u32_array(values: list[int], per_line: int = 16) -> str:
    lines: list[str] = []
    for i in range(0, len(values), per_line):
        chunk = ", ".join(f"{v}u32" for v in values[i : i + per_line])
        lines.append(f"    {chunk},")
    return "[\n" + "\n".join(lines) + "\n]"


def format_str_array(values: list[str], per_line: int = 6) -> str:
    lines: list[str] = []
    for i in range(0, len(values), per_line):
        chunk = ", ".join(blood_escape_str(v) for v in values[i : i + per_line])
        lines.append(f"    {chunk},")
    return "[\n" + "\n".join(lines) + "\n]"


def validate_languages(data: dict[str, Any]) -> None:
    if not isinstance(data, dict) or not data:
        raise ValueError("languages.json must be a non-empty JSON object")
    for name, lang in data.items():
        if not isinstance(lang, dict):
            raise ValueError(f"language {name!r} is not an object")
        unknown = set(lang.keys()) - EXPECTED_KEYS
        if unknown:
            raise ValueError(f"language {name!r} has unknown keys: {sorted(unknown)}")
        for q in lang.get("quotes") or []:
            qu = set(q.keys()) - EXPECTED_QUOTE_KEYS
            if qu:
                raise ValueError(f"language {name!r} quote has unknown keys: {sorted(qu)}")
        for h in lang.get("heuristics") or []:
            hu = set(h.keys()) - EXPECTED_HEURISTIC_KEYS
            if hu:
                raise ValueError(f"language {name!r} heuristic has unknown keys: {sorted(hu)}")
        for pair in lang.get("multi_line") or []:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError(f"language {name!r} has malformed multi_line entry: {pair!r}")


def generate_blood(input_path: pathlib.Path, extra_path: pathlib.Path | None = None) -> str:
    with input_path.open("rb") as f:
        data: dict[str, Any] = json.load(f)

    validate_languages(data)

    merged_extra = False
    if extra_path is not None and extra_path.is_file():
        with extra_path.open("rb") as f:
            extra_data: dict[str, Any] = json.load(f)
        validate_languages(extra_data)
        collisions = sorted(set(data.keys()) & set(extra_data.keys()))
        if collisions:
            raise ValueError(
                f"extra languages in {extra_path.name} collide with upstream languages.json: {collisions}"
            )
        data.update(extra_data)
        merged_extra = True

    # Canonical UTF-8 byte order (matches Go string `<` and Blood `str.cmp`).
    lang_names = sorted(data.keys(), key=lambda s: s.encode("utf-8"))

    # Intern all unique strings; reserve ID 0 for "".
    str_set: set[str] = set()
    for name in lang_names:
        lang = data[name]
        str_set.add(name)
        for key in (
            "extensions",
            "filenames",
            "shebangs",
            "line_comment",
            "complexitychecks",
            "complexitychecks_postfix",
            "complexitychecks_postfix_excludes",
            "codetokens",
            "keywords",
        ):
            for s in lang.get(key) or []:
                str_set.add(s)
        for pair in lang.get("multi_line") or []:
            str_set.add(pair[0])
            str_set.add(pair[1])
        for q in lang.get("quotes") or []:
            str_set.add(q.get("start", ""))
            str_set.add(q.get("end", ""))
        for h in lang.get("heuristics") or []:
            str_set.add(h.get("pattern", ""))
            for lit in h.get("literals") or []:
                str_set.add(lit)
        if lang.get("escape"):
            str_set.add(lang["escape"])
        if lang.get("closerescapes"):
            str_set.add(lang["closerescapes"])

    str_set.discard("")
    pool_list = [""] + sorted(str_set, key=lambda s: s.encode("utf-8"))
    if len(pool_list) > 65535:
        raise ValueError(f"string pool overflow: {len(pool_list)} > 65535")
    str_id: dict[str, int] = {s: idx for idx, s in enumerate(pool_list)}

    pool_buf = bytearray()
    pool_offsets: list[int] = [0]
    for s in pool_list:
        pool_buf.extend(s.encode("utf-8"))
        pool_offsets.append(len(pool_buf))

    rec_buf = bytearray()
    rec_offsets: list[int] = []

    def put_u16(val: int) -> None:
        if val < 0 or val > 65535:
            raise ValueError(f"u16 out of range: {val}")
        rec_buf.extend(struct.pack("<H", val))

    def put_str_list(items: list[str]) -> None:
        put_u16(len(items))
        for item in items:
            put_u16(str_id[item])

    for name in lang_names:
        lang = data[name]
        rec_offsets.append(len(rec_buf))

        # Detection prefix (name + extensions + filenames + shebangs) comes first
        # so fast startup key indexing does not touch the rest of the record.
        put_u16(str_id[name])
        put_str_list(lang.get("extensions") or [])
        put_str_list(lang.get("filenames") or [])
        put_str_list(lang.get("shebangs") or [])

        # Packed boolean flags (bitmask).
        flags = 0
        if lang.get("extensionFile", False):
            flags |= 1 << 0
        if lang.get("nestedmultiline", False):
            flags |= 1 << 1
        if lang.get("linesplice", False):
            flags |= 1 << 2
        if lang.get("doubledquote", False):
            flags |= 1 << 3
        if lang.get("caseinsensitive", False):
            flags |= 1 << 4
        if lang.get("commentisword", False):
            flags |= 1 << 5
        if lang.get("heredoc", False):
            flags |= 1 << 6
        put_u16(flags)

        put_u16(str_id[lang.get("escape", "")])
        put_u16(str_id[lang.get("closerescapes", "")])

        put_str_list(lang.get("line_comment") or [])
        put_str_list(lang.get("complexitychecks") or [])
        put_str_list(lang.get("complexitychecks_postfix") or [])
        put_str_list(lang.get("complexitychecks_postfix_excludes") or [])
        put_str_list(lang.get("codetokens") or [])
        put_str_list(lang.get("keywords") or [])

        ml = lang.get("multi_line") or []
        put_u16(len(ml))
        for pair in ml:
            put_u16(str_id[pair[0]])
            put_u16(str_id[pair[1]])

        quotes = lang.get("quotes") or []
        put_u16(len(quotes))
        for q in quotes:
            put_u16(str_id[q.get("start", "")])
            put_u16(str_id[q.get("end", "")])
            qflags = 0
            if q.get("ignoreEscape", False):
                qflags |= 1 << 0
            if q.get("docString", False):
                qflags |= 1 << 1
            if q.get("delimited", False):
                qflags |= 1 << 2
            rec_buf.append(qflags)

        heuristics = lang.get("heuristics") or []
        put_u16(len(heuristics))
        for h in heuristics:
            put_u16(str_id[h.get("pattern", "")])
            rec_buf.append(1 if h.get("anchored", False) else 0)
            put_str_list(h.get("literals") or [])

    lang_count = len(lang_names)
    pool_bytes = bytes(pool_buf)
    rec_bytes = bytes(rec_buf)

    source_desc = (
        "ref/scc/languages.json + languages_extra.json"
        if merged_extra
        else "ref/scc/languages.json"
    )

    code = f"""// AUTO-GENERATED by scripts/gen_languages.py from {source_desc}.
// DO NOT EDIT BY HAND. Run `python3 scripts/gen_languages.py` to regenerate.
namespace scc_blood

/// Total number of compiled-in languages from `{source_desc}`.
pub const BUILTIN_LANGUAGE_COUNT: u64 = {lang_count}

const BUILTIN_LANG_NAMES: [str; {lang_count}] = {format_str_array(lang_names)}

const BUILTIN_STR_POOL: [u8; {len(pool_bytes)}] = {blood_escape_bytes(pool_bytes)}

const BUILTIN_STR_OFFSETS: [u32; {len(pool_offsets)}] = {format_u32_array(pool_offsets)}

const BUILTIN_LANG_RECORDS: [u8; {len(rec_bytes)}] = {blood_escape_bytes(rec_bytes)}

const BUILTIN_LANG_OFFSETS: [u32; {lang_count}] = {format_u32_array(rec_offsets)}

priv fn pool_str(id: u16) -> str {{
    let idx = id.to_u64()
    let start = BUILTIN_STR_OFFSETS[idx].to_u64()
    let end = BUILTIN_STR_OFFSETS[idx + 1].to_u64()
    if start == end {{
        return ""
    }}
    std.text.from_utf8_lossy(BUILTIN_STR_POOL[start..end])
}}

priv fn read_u16_le(mut pos: u64) -> u16 {{
    let lo = BUILTIN_LANG_RECORDS[pos].to_u16()
    let hi = BUILTIN_LANG_RECORDS[pos + 1].to_u16()
    pos += 2
    lo | (hi << 8)
}}

priv fn read_u8_at(mut pos: u64) -> u8 {{
    let b = BUILTIN_LANG_RECORDS[pos]
    pos += 1
    b
}}

priv fn read_str_list(mut pos: u64) -> Vec<str> {{
    let count = read_u16_le(mut pos).to_u64()
    if count == 0 {{
        return []
    }}
    let out = Vec.with_capacity<str>(count)
    for _ in 0..count {{
        let id = read_u16_le(mut pos)
        out.push(pool_str(id))
    }}
    out
}}

/// Returns the total number of built-in languages ({lang_count}).
pub fn builtin_language_count() -> u64 {{
    BUILTIN_LANGUAGE_COUNT
}}

/// Returns the canonical name of built-in language `idx` with zero heap allocation.
priv fn builtin_language_name(idx: u64) -> str requires idx < BUILTIN_LANGUAGE_COUNT {{
    BUILTIN_LANG_NAMES[idx]
}}

/// O(log N) binary search for a built-in language index by exact name (zero heap allocation).
priv fn builtin_language_index(name: str) -> Option<u64> {{
    let lo: u64 = 0
    let hi: u64 = BUILTIN_LANGUAGE_COUNT
    while lo < hi {{
        let mid = lo + ((hi - lo) / 2)
        match name.cmp(BUILTIN_LANG_NAMES[mid]) {{
            .Equal => return .Some(mid),
            .Less => hi = mid,
            .Greater => lo = mid + 1,
        }}
    }}
    .None
}}

/// Reads only `(name, extensions, filenames, shebangs)` for language `idx` without decoding
/// comments, quotes, complexity checks, or heuristics.
pub fn builtin_language_detection_keys(idx: u64) -> (str, Vec<str>, Vec<str>, Vec<str>) requires idx < BUILTIN_LANGUAGE_COUNT {{
    let pos = BUILTIN_LANG_OFFSETS[idx].to_u64()
    let name = pool_str(read_u16_le(mut pos))
    let extensions = read_str_list(mut pos)
    let filenames = read_str_list(mut pos)
    let shebangs = read_str_list(mut pos)
    (name, extensions, filenames, shebangs)
}}

/// Lazily decodes a single built-in `LanguageDef` at `idx` in O(1) seek time.
priv fn builtin_language_at(idx: u64) -> LanguageDef requires idx < BUILTIN_LANGUAGE_COUNT {{
    let pos = BUILTIN_LANG_OFFSETS[idx].to_u64()
    let name = pool_str(read_u16_le(mut pos))
    let extensions = read_str_list(mut pos)
    let filenames = read_str_list(mut pos)
    let shebangs = read_str_list(mut pos)

    let flags = read_u16_le(mut pos)
    let escape = pool_str(read_u16_le(mut pos))
    let closer_escapes = pool_str(read_u16_le(mut pos))

    let line_comment = read_str_list(mut pos)
    let complexity_checks = read_str_list(mut pos)
    let complexity_checks_postfix = read_str_list(mut pos)
    let complexity_checks_postfix_excludes = read_str_list(mut pos)
    let code_tokens = read_str_list(mut pos)
    let keywords = read_str_list(mut pos)

    let ml_count = read_u16_le(mut pos).to_u64()
    let multi_line = Vec.with_capacity<MultiLinePair>(ml_count)
    for _ in 0..ml_count {{
        let open = pool_str(read_u16_le(mut pos))
        let close = pool_str(read_u16_le(mut pos))
        multi_line.push(MultiLinePair {{ open, close }})
    }}

    let q_count = read_u16_le(mut pos).to_u64()
    let quotes = Vec.with_capacity<QuoteDef>(q_count)
    for _ in 0..q_count {{
        let start = pool_str(read_u16_le(mut pos))
        let end = pool_str(read_u16_le(mut pos))
        let qflags = read_u8_at(mut pos)
        quotes.push(QuoteDef {{
            start,
            end,
            ignore_escape: (qflags & 1u8) != 0u8,
            doc_string: (qflags & 2u8) != 0u8,
            delimited: (qflags & 4u8) != 0u8,
        }})
    }}

    let h_count = read_u16_le(mut pos).to_u64()
    let heuristics = Vec.with_capacity<HeuristicDef>(h_count)
    for _ in 0..h_count {{
        let pattern = pool_str(read_u16_le(mut pos))
        let anchored = read_u8_at(mut pos) != 0u8
        let literals = read_str_list(mut pos)
        heuristics.push(HeuristicDef {{ pattern, literals, anchored }})
    }}

    LanguageDef {{
        name,
        line_comment,
        complexity_checks,
        complexity_checks_postfix,
        complexity_checks_postfix_excludes,
        extensions,
        multi_line,
        quotes,
        keywords,
        heuristics,
        filenames,
        shebangs,
        extension_file: (flags & 1u16) != 0u16,
        nested_multi_line: (flags & 2u16) != 0u16,
        line_splice: (flags & 4u16) != 0u16,
        escape,
        doubled_quote: (flags & 8u16) != 0u16,
        closer_escapes,
        case_insensitive: (flags & 16u16) != 0u16,
        comment_is_word: (flags & 32u16) != 0u16,
        code_tokens,
        heredoc: (flags & 64u16) != 0u16,
    }}
}}

/// Looks up a built-in language by exact name and lazily decodes it.
priv fn builtin_language_by_name(name: str) -> Option<LanguageDef> {{
    if builtin_language_index(name) is .Some(idx) {{
        .Some(builtin_language_at(idx))
    }} else {{
        .None
    }}
}}

/// Materializes all {lang_count} built-in languages in canonical alphabetical order.
priv fn builtin_languages() -> Vec<LanguageDef> {{
    let out = Vec.with_capacity<LanguageDef>(BUILTIN_LANGUAGE_COUNT)
    for i in 0..BUILTIN_LANGUAGE_COUNT {{
        out.push(builtin_language_at(i))
    }}
    out
}}
"""
    return code


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Generate src/languages_data.blood from ref/scc/languages.json")
    parser.add_argument(
        "--input",
        type=pathlib.Path,
        default=repo_root / "ref" / "scc" / "languages.json",
        help="Path to upstream languages.json",
    )
    parser.add_argument(
        "--extra",
        type=str,
        default=str(repo_root / "languages_extra.json"),
        help="Optional extra languages JSON overlay merged without overriding upstream (empty string disables)",
    )
    parser.add_argument(
        "--output",
        type=pathlib.Path,
        default=repo_root / "src" / "languages_data.blood",
        help="Path to generated Blood file",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify output file is up-to-date without modifying it",
    )
    args = parser.parse_args()

    extra_path = pathlib.Path(args.extra) if args.extra else None
    generated = generate_blood(args.input, extra_path)

    if args.check:
        if not args.output.exists():
            print(f"error: {args.output} does not exist; run scripts/gen_languages.py", file=sys.stderr)
            return 1
        existing = args.output.read_text(encoding="utf-8")
        if existing != generated:
            print(
                f"error: {args.output} is out of date with {args.input}; run scripts/gen_languages.py",
                file=sys.stderr,
            )
            return 1
        print(f"ok: {args.output} is up to date ({len(generated)} bytes)")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(generated, encoding="utf-8")
    print(f"generated {args.output} ({len(generated)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
