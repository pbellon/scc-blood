#!/usr/bin/env python3
"""Deterministic synthetic edge-case corpus generator for scc-blood parity testing.

Generates a byte-for-byte reproducible directory tree covering LOC-counting,
language detection, encoding, binary/minified/generated, duplicate/DRYness,
shebang, and walker/.gitignore edge cases.

Usage:
    python3 bench/gen_edge_corpus.py [--out DIR] [--verify]
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

DEFAULT_OUT = Path(__file__).resolve().parent / "corpus_edge"


def build_corpus_files() -> dict[str, bytes]:
    """Return an ordered mapping of relative POSIX path -> exact file bytes."""
    files: dict[str, bytes] = {}

    def add(relpath: str, data: str | bytes) -> None:
        if isinstance(data, str):
            raw = data.encode("utf-8")
        else:
            raw = data
        if relpath in files:
            raise ValueError(f"duplicate corpus path: {relpath}")
        files[relpath] = raw

    # ------------------------------------------------------------------
    # 1. Single-line, multi-line & nested comments + strings across langs
    # ------------------------------------------------------------------
    add(
        "comments/rust_nested.rs",
        (
            "// Single-line comment\n"
            "/// Doc comment line\n"
            "\n"
            "/* Outer block comment\n"
            "   /* Nested level 1\n"
            "      /* Nested level 2 */\n"
            "      still level 1\n"
            "   */\n"
            "   still outer\n"
            "*/\n"
            "fn classify(n: i32) -> &'static str {\n"
            '    let s1 = "/* not a comment */ // also not";\n'
            '    let s2 = "escaped \\" quote /* still string */";\n'
            '    let raw = r#"/* raw string comment */\n'
            '// still inside raw string\n'
            '"#;\n'
            "    let ch = '/'; /* inline block comment */\n"
            "    if n > 0 && n < 10 {\n"
            "        match n {\n"
            "            1 | 2 => s1,\n"
            "            _ => raw,\n"
            "        }\n"
            "    } else if n == 0 || ch == '/' {\n"
            "        s2\n"
            "    } else {\n"
            '        "other"\n'
            "    }\n"
            "}\n"
        ),
    )

    add(
        "comments/haskell_nested.hs",
        (
            "-- Haskell single-line comment\n"
            "\n"
            "{- Outer Haskell comment\n"
            "   {- Nested Haskell comment -}\n"
            "   still outer comment\n"
            "-}\n"
            "module Edge where\n"
            "\n"
            "greet :: Int -> String\n"
            "greet n =\n"
            '  let s = "-- not a comment {- neither is this -}"\n'
            '      e = "escaped \\" quote -- still string"\n'
            "  in if n > 0\n"
            "       then s\n"
            "       else case n of\n"
            "         0 -> e {- trailing block comment -}\n"
            '         _ -> "neg"\n'
        ),
    )

    add(
        "comments/c_edge.c",
        (
            "/* C multi-line header\n"
            " * second line\n"
            " */\n"
            "#include <stdio.h>\n"
            "\n"
            "// Line-spliced single-line comment \\\n"
            "int still_commented_out = 1;\n"
            "\n"
            "int compute(int x, int y) {\n"
            '    const char *a = "/* fake comment */ // fake";\n'
            '    const char *b = "escaped \\" // still string \\\\";\n'
            "    char q = '\"'; // trailing comment\n"
            "    int acc = 0; /* start multiline\n"
            "       continuation of comment\n"
            "    */ acc += (x > 0 && y > 0) ? x : y;\n"
            "    for (int i = 0; i < x; i++) {\n"
            "        if (i == 2 || i == 4) {\n"
            "            acc += (int)a[0] + (int)b[0] + (int)q;\n"
            "        }\n"
            "    }\n"
            "    switch (acc) {\n"
            "    case 0:\n"
            "        return 1;\n"
            "    default:\n"
            "        return acc;\n"
            "    }\n"
            "}\n"
        ),
    )

    add(
        "comments/python_edge.py",
        (
            '"""Module-level standalone triple double-quote docstring.\n'
            "\n"
            "Contains blank line and # hash inside docstring.\n"
            '"""\n'
            "\n"
            "# Regular hash comment\n"
            "def analyze(items):\n"
            "    '''Standalone single-quote docstring inside function.'''\n"
            '    assigned_doc = """Not a docstring, assigned to variable.\n'
            "    # still inside string\n"
            '    """\n'
            "    inline_str = '# not a comment'  # real inline comment\n"
            '    esc = "quote \\" # still string \\\\"\n'
            '    raw_s = r"raw \\" string"\n'
            "    total = 0\n"
            "    for item in items:\n"
            "        if item > 0 and item != 5:\n"
            "            total += item\n"
            "        elif item < 0 or item == 5:\n"
            "            total -= 1\n"
            "    return total + len(assigned_doc) + len(inline_str) + len(esc) + len(raw_s)\n"
        ),
    )

    add(
        "comments/html_edge.html",
        (
            "<!DOCTYPE html>\n"
            "<!-- Single line HTML comment -->\n"
            "<html>\n"
            "  <!--\n"
            "    Multi-line HTML comment\n"
            "  -->\n"
            "  <body>\n"
            '    <p title="<!-- not a comment -->">Hello</p>\n'
            "    <div>Inline</div><!-- trailing comment -->\n"
            "  </body>\n"
            "</html>\n"
        ),
    )

    add(
        "comments/shell_edge.sh",
        (
            "#!/usr/bin/env bash\n"
            "# Shell script comment\n"
            "\n"
            'MSG="hello # not a comment \\"quoted\\""\n'
            "SINGLE='also # not a comment'\n"
            "\n"
            "cat <<EOF\n"
            "# Line inside heredoc body\n"
            "value=$MSG\n"
            "EOF\n"
            "\n"
            'if [ -n "$MSG" ] && [ -n "$SINGLE" ]; then\n'
            '    echo "$MSG"\n'
            "elif [ -z \"$MSG\" ] || false; then\n"
            '    echo "empty"\n'
            "fi\n"
        ),
    )

    add(
        "comments/go_edge.go",
        (
            "// Package edge tests Go lexer cases.\n"
            "package edge\n"
            "\n"
            "/* Block comment\n"
            "   spanning lines\n"
            "*/\n"
            "func Walk(xs []int) int {\n"
            "    raw := `/* not a comment */\n"
            "// also not a comment`\n"
            '    esc := "quote \\" // not a comment"\n'
            "    r := '\"'\n"
            "    sum := len(raw) + len(esc) + int(r)\n"
            "    for _, x := range xs {\n"
            "        if x > 0 && x < 100 {\n"
            "            sum += x\n"
            "        } else if x < 0 || x == 999 {\n"
            "            sum -= 1\n"
            "        }\n"
            "    }\n"
            "    return sum\n"
            "}\n"
        ),
    )

    add(
        "comments/sql_edge.sql",
        (
            "-- SQL single-line comment\n"
            "/* SQL block\n"
            "   comment */\n"
            "SELECT\n"
            "    id,\n"
            "    '-- not a comment' AS tag,\n"
            "    'it''s /* also not a comment */' AS note,\n"
            "    CASE WHEN active = 1 THEN 'yes' ELSE 'no' END AS status\n"
            "FROM users\n"
            "WHERE active = 1 AND deleted_at IS NULL;\n"
        ),
    )

    add(
        "comments/lua_edge.lua",
        (
            "-- Lua single-line comment\n"
            "--[[\n"
            "  Lua multi-line comment\n"
            "]]\n"
            "--[=[\n"
            "  Lua level-1 comment containing [[ brackets ]]\n"
            "]=]\n"
            "local long_s = [[\n"
            "  -- not a comment inside long string\n"
            "]]\n"
            'local s = "escaped \\" -- not comment"\n'
            "local function score(n)\n"
            "    if n > 10 and n < 20 then\n"
            "        return n + #long_s + #s\n"
            "    elseif n == 0 or n < 0 then\n"
            "        return 0\n"
            "    end\n"
            "    return 1\n"
            "end\n"
        ),
    )

    # ------------------------------------------------------------------
    # 2. Tricky string escaping / verbatim / raw strings
    # ------------------------------------------------------------------
    add(
        "strings/csharp_verbatim.cs",
        (
            "// C# verbatim and doubled-quote strings\n"
            "public class Demo {\n"
            '    public string A = @"\\"; // backslash is literal in verbatim string\n'
            '    public string B = @"say ""hi"" // not a comment";\n'
            '    public string C = "regular \\" /* not comment */";\n'
            "    public int Count(int n) => (n > 0 && n < 5) ? n : 0;\n"
            "}\n"
        ),
    )

    add(
        "strings/cpp_raw.cpp",
        (
            "// C++ raw string literals\n"
            "#include <string>\n"
            'const char *r1 = R"delim(/* not a comment */\n'
            '// still raw string\n'
            ')delim";\n'
            'const char *r2 = R"(// empty delim raw)";\n'
            "int f(int x) {\n"
            "    if (x > 0 || x < -10) return x;\n"
            "    return 0;\n"
            "}\n"
        ),
    )

    add(
        "strings/nix_indented.nix",
        (
            "# Nix comment\n"
            "/* Nix block comment */\n"
            "{\n"
            "  script = ''\n"
            "    # inside indented string\n"
            "    echo ''${HOME}\n"
            "    echo '''not closed'''\n"
            "    echo ''\\n\n"
            "  '';\n"
            "  ok = if true then 1 else 2;\n"
            "}\n"
        ),
    )

    # ------------------------------------------------------------------
    # 3. Line endings, empty/whitespace, BOM, multibyte UTF-8
    # ------------------------------------------------------------------
    add("line_endings/empty.py", b"")
    add("line_endings/whitespace_only.go", b"   \n\t\t\n  \t  \n")
    add("line_endings/whitespace_no_nl.c", b"   \t  ")
    add("line_endings/one_line_no_nl.py", b"x = 42")
    add("line_endings/one_newline.py", b"\n")

    add(
        "line_endings/crlf.go",
        (
            "// CRLF Go file\r\n"
            "package crlf\r\n"
            "\r\n"
            "func Sum(a, b int) int {\r\n"
            "    if a > 0 && b > 0 {\r\n"
            "        return a + b\r\n"
            "    }\r\n"
            "    return 0\r\n"
            "}\r\n"
        ).encode("utf-8"),
    )

    add(
        "line_endings/crlf_no_eof_nl.js",
        (
            "// CRLF without trailing newline\r\n"
            "\r\n"
            "function add(a, b) {\r\n"
            "  return a + b;\r\n"
            "}"
        ).encode("utf-8"),
    )

    add(
        "line_endings/lone_cr.py",
        (
            "# Lone CR line endings\r"
            "\r"
            "def f(x):\r"
            "    if x > 0:\r"
            "        return x\r"
            "    return 0\r"
        ).encode("utf-8"),
    )

    add(
        "line_endings/utf8_bom_multibyte.py",
        b"\xef\xbb\xbf"
        + (
            "# UTF-8 BOM + multibyte: café, naïve, 中文, 日本語, 🚀\n"
            "\n"
            'GREETING = "Bonjour Lyon — 你好世界 — 🚀"\n'
            "\n"
            "def greet(name):\n"
            '    if name and name != "ø":\n'
            '        return f"{GREETING}: {name}"\n'
            "    return GREETING\n"
        ).encode("utf-8"),
    )

    add("line_endings/utf8_bom_only.c", b"\xef\xbb\xbf")

    # ------------------------------------------------------------------
    # 4. Binary (NUL), minified single-long-line JS, generated headers
    # ------------------------------------------------------------------
    add(
        "special/binary_nul.c",
        b"/* looks like C at the start */\nint x = 1;\n\x00\x01\x02\x03binary\x00payload\xff\xfe\n",
    )

    # Single line > 400 bytes (> default 255 avg bytes/line threshold for minified)
    minified_parts = [
        f"function fn{i}(a,b){{return(a>{i}&&b<{i+10})?(a+b*{i}):(a-b);}}"
        for i in range(1, 10)
    ]
    add("special/minified.js", "".join(minified_parts) + "\n")

    add(
        "special/generated_do_not_edit.go",
        (
            "// Code generated by gen_edge_corpus. DO NOT EDIT.\n"
            "package generated\n"
            "\n"
            "var Version = \"1.0.0\"\n"
            "func GetVersion() string {\n"
            "    return Version\n"
            "}\n"
        ),
    )

    add(
        "special/generated_xml_tag.cs",
        (
            "// <auto-generated />\n"
            "namespace Generated {\n"
            "    public static class Info {\n"
            "        public static int Value => 42;\n"
            "    }\n"
            "}\n"
        ),
    )

    # ------------------------------------------------------------------
    # 5. Exact duplicates + shared lines (for -d / --uloc / --dryness)
    # ------------------------------------------------------------------
    dup_payload = (
        "# Duplicate payload for -d and DRYness testing\n"
        "def shared_helper(values):\n"
        "    acc = 0\n"
        "    for v in values:\n"
        "        if v > 0:\n"
        "            acc += v\n"
        "    return acc\n"
    )
    add("duplicates/dup_a.py", dup_payload)
    add("duplicates/dup_b.py", dup_payload)
    add("duplicates/sub/dup_c.py", dup_payload)
    add(
        "duplicates/unique.py",
        (
            "# Unique file sharing some exact lines with dup_a.py\n"
            "def distinct_helper(values):\n"
            "    acc = 0\n"
            "    for v in values:\n"
            "        if v > 0:\n"
            "            acc += v * 2\n"
            "    return acc\n"
        ),
    )

    # ------------------------------------------------------------------
    # 6. Extensionless shebang files + unknown extensionless file
    # ------------------------------------------------------------------
    add(
        "shebangs/py_tool",
        (
            "#!/usr/bin/env python3\n"
            "# Extensionless python script\n"
            "import sys\n"
            "\n"
            "if len(sys.argv) > 1:\n"
            "    print(sys.argv[1])\n"
        ),
    )

    add(
        "shebangs/bash_tool",
        (
            "#!/bin/bash\n"
            "# Extensionless bash script\n"
            "set -euo pipefail\n"
            "\n"
            'if [ "$#" -gt 0 ]; then\n'
            '    echo "$1"\n'
            "fi\n"
        ),
    )

    add(
        "shebangs/sh_tool",
        (
            "#!/bin/sh\n"
            "# POSIX sh script\n"
            "echo ok\n"
        ),
    )

    add(
        "shebangs/unknown_extless",
        "plain content without shebang or extension\nsecond line\n",
    )

    add(
        "special/mystery.unknownext",
        "line one of an unrecognized extension\n\nline three\n",
    )

    # ------------------------------------------------------------------
    # 7. Nested .gitignore (wildcards, dir rules, ! negation, **),
    #    .ignore, .sccignore, hidden dotfiles/dotdirs, excluded dir
    # ------------------------------------------------------------------
    add(
        "ignores/.gitignore",
        (
            "*.ignored.py\n"
            "ignored_dir/\n"
            "!keep.ignored.py\n"
            "**/deep_skip/*.js\n"
        ),
    )
    add("ignores/should_skip.ignored.py", "# ignored by wildcard\nx = 1\n")
    add("ignores/keep.ignored.py", "# rescued by negation\nx = 2\n")
    add("ignores/kept.py", "# normal kept file\nx = 3\n")
    add("ignores/ignored_dir/inside.py", "# inside ignored_dir\nx = 4\n")

    add(
        "ignores/nested/.gitignore",
        (
            "local_skip.go\n"
            "!local_keep.ignored.py\n"
        ),
    )
    add("ignores/nested/local_skip.go", "package nested\nvar Skip = 1\n")
    add("ignores/nested/local_keep.go", "package nested\nvar Keep = 2\n")
    add("ignores/nested/local_keep.ignored.py", "# negated in nested gitignore\nx = 5\n")
    add("ignores/nested/deep_skip/skip_me.js", "const skip = 1;\n")
    add("ignores/nested/deep_skip/keep_me.py", "# not .js so kept\ny = 6\n")

    add("ignores/.ignore", "ignored_by_dotignore.rs\n")
    add("ignores/ignored_by_dotignore.rs", "fn skipped_by_dotignore() -> i32 { 1 }\n")

    add("ignores/.sccignore", "ignored_by_sccignore.c\n")
    add("ignores/ignored_by_sccignore.c", "int skipped_by_sccignore(void) { return 1; }\n")

    add("ignores/.hidden_file.py", "# hidden dotfile\nhidden_val = 7\n")
    add("ignores/.hidden_dir/inside_hidden.go", "package hidden\nvar Hidden = 8\n")
    add("ignores/excluded_me/skip_via_flag.py", "# excluded when --exclude-dir excluded_me\nz = 9\n")

    # ------------------------------------------------------------------
    # 8. Shared-extension (.h) heuristic disambiguation
    # ------------------------------------------------------------------
    add(
        "shared_ext/header_c.h",
        (
            "#ifndef HEADER_C_H\n"
            "#define HEADER_C_H\n"
            "typedef struct { int x; int y; } Point;\n"
            "int point_sum(const Point *p);\n"
            "#endif\n"
        ),
    )

    add(
        "shared_ext/header_cpp.h",
        (
            "#pragma once\n"
            "#include <vector>\n"
            "namespace demo {\n"
            "class Widget {\n"
            "public:\n"
            "    std::vector<int> values;\n"
            "    int count() const;\n"
            "};\n"
            "}\n"
        ),
    )

    add(
        "shared_ext/header_objc.h",
        (
            "#import <Foundation/Foundation.h>\n"
            "@interface Widget : NSObject\n"
            "@property (nonatomic, copy) NSString *title;\n"
            "- (void)refresh;\n"
            "@end\n"
        ),
    )

    return files


def generate_corpus(out_dir: Path) -> tuple[int, int, str]:
    """Generate the edge-case corpus cleanly into out_dir.

    Returns (file_count, total_bytes, sha256_manifest_digest).
    """
    files = build_corpus_files()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_hash = hashlib.sha256()
    total_bytes = 0

    for relpath in sorted(files.keys()):
        data = files[relpath]
        target = out_dir / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        total_bytes += len(data)
        file_digest = hashlib.sha256(data).hexdigest()
        manifest_hash.update(f"{relpath}\t{len(data)}\t{file_digest}\n".encode("utf-8"))

    return len(files), total_bytes, manifest_hash.hexdigest()


def verify_corpus(out_dir: Path) -> bool:
    """Verify out_dir matches build_corpus_files() byte-for-byte with zero extras."""
    expected = build_corpus_files()
    if not out_dir.is_dir():
        print(f"ERROR: {out_dir} does not exist", file=sys.stderr)
        return False

    actual_paths = sorted(
        p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*") if p.is_file()
    )
    expected_paths = sorted(expected.keys())

    if actual_paths != expected_paths:
        missing = sorted(set(expected_paths) - set(actual_paths))
        extra = sorted(set(actual_paths) - set(expected_paths))
        print(f"ERROR: file set mismatch: missing={missing} extra={extra}", file=sys.stderr)
        return False

    for relpath in expected_paths:
        got = (out_dir / relpath).read_bytes()
        if got != expected[relpath]:
            print(
                f"ERROR: content mismatch for {relpath}: got {len(got)}B, expected {len(expected[relpath])}B",
                file=sys.stderr,
            )
            return False

    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic scc-blood edge-case corpus.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output directory (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify existing output directory matches generator byte-for-byte without modifying it.",
    )
    args = parser.parse_args()

    if args.verify:
        ok = verify_corpus(args.out)
        if ok:
            files = build_corpus_files()
            total_bytes = sum(len(b) for b in files.values())
            print(f"OK: {args.out} matches byte-for-byte ({len(files)} files, {total_bytes} bytes)")
            return 0
        return 1

    count, total_bytes, digest = generate_corpus(args.out)
    print(f"Generated {count} files ({total_bytes} bytes) in {args.out} [sha256:{digest[:16]}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
