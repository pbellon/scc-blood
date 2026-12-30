#!/usr/bin/env python3
"""Deterministic synthetic large multi-language repository generator (~6,000 files, ~70 MiB).

Pure Python 3 stdlib, fixed seed, zero network, reproducible byte-for-byte.
Covers Go, Rust, JavaScript, TypeScript, Python, C, C++, HTML, CSS, JSON, and Markdown
across nested directories with root/nested .gitignore rules, realistic comments/strings/
docstrings/regexes/complexity keywords, ~5% exact duplicates, and ignored build dirs.

Usage:
    python3 bench/gen_large_corpus.py --out /tmp/scc-blood-large-6k
    python3 bench/gen_large_corpus.py --out /tmp/scc-blood-large-6k --files 6000 --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

SEED = 20260412
DEFAULT_FILES = 6000

# Language weights summing to 6000 for default run (11 realistic languages)
LANG_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("go", 1000),
    ("rust", 800),
    ("js", 700),
    ("ts", 700),
    ("py", 700),
    ("c", 450),
    ("c_h", 150),
    ("cpp", 450),
    ("cpp_h", 150),
    ("html", 250),
    ("css", 250),
    ("json", 200),
    ("md", 200),
)

WORDS = (
    "alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "gamma", "helix",
    "index", "journal", "kernel", "ledger", "matrix", "nexus", "oracle", "packet",
    "quorum", "router", "schema", "tensor", "uplink", "vector", "worker", "xenon",
    "yield", "zephyr", "buffer", "cache", "driver", "engine", "filter", "gateway",
)


def _gen_go(idx: int, rng: random.Random, blocks: int) -> str:
    pkg = f"svc{idx % 32:02d}"
    parts = [
        f"// Package {pkg} implements deterministic workload module {idx}.\n",
        f"package {pkg}\n\n",
        "/*\n * Multi-line header comment for Go benchmark fixture.\n"
        f" * Module ID: {idx} — contains // fake inline and \"string\" notes.\n */\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 3) % len(WORDS)]
        w2 = WORDS[(idx + b * 7 + 5) % len(WORDS)]
        k = rng.randint(1, 50)
        parts.append(
            f"// Compute{b}_{w1} aggregates {w2} entries with branch checks.\n"
            f"func Compute{idx}_{b}_{w1}(items []int, limit int) (int, string) {{\n"
            f'\traw := `/* not a comment in raw string {idx}_{b} */\n'
            f"// still inside raw backtick literal {w1}\n`\n"
            f'\tlabel := "entry \\"{w1}\\" // fake comment /* fake block */"\n'
            f"\tsep := '/'\n"
            f"\tacc := len(raw) + len(label) + int(sep)\n"
            f"\tfor i, v := range items {{\n"
            f"\t\tif v > {k} && i < limit {{\n"
            f"\t\t\tacc += v * 2\n"
            f"\t\t}} else if v < 0 || v == {k + 17} {{\n"
            f"\t\t\tacc -= 1\n"
            f"\t\t}} else {{\n"
            f"\t\t\tacc += i\n"
            f"\t\t}}\n"
            f"\t}}\n"
            f"\tswitch acc % 4 {{\n"
            f"\tcase 0:\n"
            f'\t\treturn acc, "{w1}"\n'
            f"\tcase 1, 2:\n"
            f'\t\treturn acc + 1, "{w2}"\n'
            f"\tdefault:\n"
            f"\t\treturn acc, label\n"
            f"\t}}\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_rust(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"//! Crate module rs_{idx:04d} for benchmark workload.\n",
        "/* Outer block comment\n"
        "   /* Nested Rust block comment level 1 */\n"
        "   still inside outer comment\n"
        "*/\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 5) % len(WORDS)]
        k = rng.randint(2, 64)
        parts.append(
            f"/// Processes `{w1}` slice and returns folded score.\n"
            f"pub fn eval_{idx}_{b}_{w1}(xs: &[i64], cap: usize) -> Result<i64, &'static str> {{\n"
            f'    let raw = r#"/* nested /* not comment */ */ // {w1}"#;\n'
            f'    let escaped = "escaped \\" // still string {idx}_{b}";\n'
            f"    let slash = '/'; /* inline block comment */\n"
            f"    let quote = '\"';\n"
            f"    let mut total = (raw.len() + escaped.len()) as i64 + (slash as i64) + (quote as i64);\n"
            f"    for (i, &x) in xs.iter().enumerate() {{\n"
            f"        if i >= cap || x == -{k} {{\n"
            f"            break;\n"
            f"        }} else if x > {k} && x < {k * 4} {{\n"
            f"            total += match x % 3 {{\n"
            f"                0 => x * 2,\n"
            f"                1 => x + 1,\n"
            f"                _ => x - 1,\n"
            f"            }};\n"
            f"        }}\n"
            f"    }}\n"
            f"    if total < 0 {{\n"
            f'        return Err("{w1}_underflow");\n'
            f"    }}\n"
            f"    Ok(total)\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_js(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"// JavaScript benchmark fixture module js_{idx:04d}\n",
        "/* Multi-line JS header comment\n"
        " * Tests regex literals, template strings, and complexity branches.\n */\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 4) % len(WORDS)]
        k = rng.randint(1, 40)
        parts.append(
            f"// Transform {w1} records (block {b})\n"
            f"export function transform_{idx}_{b}_{w1}(rows, opts) {{\n"
            f"  const re = /{w1}\\/[a-z0-9_]+\\d+/gi; // regex literal with escaped slash\n"
            f'  const msg = "/* not comment */ // {w1} \\"quoted\\"";\n'
            f"  const tpl = `template // {idx}_{b} ${{rows.length}}`;\n"
            f"  let score = msg.length + tpl.length;\n"
            f"  for (let i = 0; i < rows.length; i++) {{\n"
            f"    const item = rows[i];\n"
            f"    if (item && re.test(String(item)) && i < {k + 20}) {{\n"
            f"      score += opts ? opts.weight : 1;\n"
            f"    }} else if (i % 5 === 0 || score > 1000) {{\n"
            f"      score -= 1;\n"
            f"    }}\n"
            f"  }}\n"
            f"  return score;\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_ts(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"// TypeScript benchmark fixture module ts_{idx:04d}\n",
        "/* Typed service handler with interfaces, regexes, and control flow. */\n\n",
        f"export interface Record_{idx} {{\n"
        "  readonly id: number;\n"
        "  readonly tag: string;\n"
        "  readonly active: boolean;\n"
        "}\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 6) % len(WORDS)]
        k = rng.randint(3, 45)
        parts.append(
            f"// Evaluate typed batch {b} for {w1}\n"
            f"export function evaluate_{idx}_{b}(records: ReadonlyArray<Record_{idx}>, limit: number): number {{\n"
            f"  const matcher = /^{w1}\\/[0-9]+$/i;\n"
            f'  const note: string = "// fake comment /* fake */ \\"{w1}\\"";\n'
            f"  let acc = note.length;\n"
            f"  for (const rec of records) {{\n"
            f"    if (rec.active && matcher.test(rec.tag) && rec.id > {k}) {{\n"
            f"      acc += rec.id < limit ? rec.id : limit;\n"
            f"    }} else if (!rec.active || rec.id === 0) {{\n"
            f"      acc -= 1;\n"
            f"    }}\n"
            f"  }}\n"
            f"  return acc;\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_py(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f'"""Python benchmark fixture module py_{idx:04d}.\n\n'
        f"Standalone module docstring with # hash marker and blank line.\n"
        f'"""\n\n',
        f"# Regular comment header for module {idx}\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 5 + 1) % len(WORDS)]
        k = rng.randint(1, 35)
        parts.append(
            f"def process_{idx}_{b}_{w1}(values, threshold={k}):\n"
            f"    '''Standalone single-quote docstring for {w1} block {b}.'''\n"
            f'    assigned = """Assigned triple-quoted string # not a comment {idx}_{b}"""\n'
            f"    tag = '# fake hash comment {w1}'  # real inline comment\n"
            f'    escaped = "quote \\" # still string {b}"\n'
            f"    acc = len(assigned) + len(tag) + len(escaped)\n"
            f"    for val in values:\n"
            f"        if val > threshold and val != {k + 9}:\n"
            f"            acc += val\n"
            f"        elif val < 0 or val == {k + 9}:\n"
            f"            acc -= 1\n"
            f"        else:\n"
            f"            acc += 1\n"
            f"    return acc\n\n"
        )
    return "".join(parts)


def _gen_c(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"/* C source fixture c_{idx:04d}.c\n"
        " * Exercises C block comments, line splices, strings, and branches.\n"
        " */\n"
        "#include <stddef.h>\n"
        "#include <stdint.h>\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 3 + 2) % len(WORDS)]
        k = rng.randint(1, 30)
        parts.append(
            f"// Line-spliced comment for {w1} \\\n"
            f"int unused_spliced_{idx}_{b} = 0;\n"
            f"int64_t calc_{idx}_{b}_{w1}(const int32_t *buf, size_t n) {{\n"
            f'    const char *s = "/* not comment */ // {w1} \\"esc\\"";\n'
            f"    char ch = '\"'; /* inline comment */\n"
            f"    int64_t acc = (int64_t)s[0] + (int64_t)ch;\n"
            f"    for (size_t i = 0; i < n; ++i) {{\n"
            f"        int32_t v = buf[i];\n"
            f"        if (v > {k} && v < {k + 100}) {{\n"
            f"            acc += (v & 1) ? v : (v / 2);\n"
            f"        }} else if (v < 0 || v == {k + 5}) {{\n"
            f"            acc -= 1;\n"
            f"        }}\n"
            f"    }}\n"
            f"    switch (acc & 3) {{\n"
            f"    case 0: return acc + 1;\n"
            f"    case 1: return acc + 2;\n"
            f"    default: return acc;\n"
            f"    }}\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_c_header(idx: int, rng: random.Random, blocks: int) -> str:
    guard = f"LIB_C_HDR_{idx:04d}_H"
    parts = [
        f"/* Plain C header {idx:04d} */\n",
        f"#ifndef {guard}\n#define {guard}\n\n#include <stddef.h>\n#include <stdint.h>\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 2) % len(WORDS)]
        k = rng.randint(4, 64)
        parts.append(
            f"/* Struct and inline helper {b} ({w1}) */\n"
            f"typedef struct c_rec_{idx}_{b} {{\n"
            f"    uint32_t id;\n"
            f"    int32_t value;\n"
            f"    uint16_t flags;\n"
            f"    char tag[{k}];\n"
            f"}} c_rec_{idx}_{b}_t;\n\n"
            f"extern int c_init_{idx}_{b}_{w1}(c_rec_{idx}_{b}_t *out, int32_t seed);\n"
            f"static inline int32_t c_clamp_{idx}_{b}(int32_t v, int32_t lo, int32_t hi) {{\n"
            f"    if (v < lo) return lo;\n"
            f"    if (v > hi) return hi;\n"
            f"    return v;\n"
            f"}}\n\n"
        )
    parts.append(f"#endif /* {guard} */\n")
    return "".join(parts)


def _gen_cpp(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"// C++ benchmark fixture cpp_{idx:04d}.cpp\n",
        "#include <cstdint>\n#include <string>\n#include <vector>\n\n",
        f"namespace bench_{idx % 16:02d} {{\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 5 + 3) % len(WORDS)]
        k = rng.randint(2, 50)
        parts.append(
            f"/* Evaluates C++ vector workload {b} for {w1} */\n"
            f"class Processor_{idx}_{b} {{\n"
            f"public:\n"
            f"    std::vector<int64_t> data;\n"
            f"    int64_t run(int64_t bias) const {{\n"
            f'        const char *raw = R"tag(/* not comment {idx}_{b} */\n'
            f"// still inside C++ raw literal {w1}\n"
            f')tag";\n'
            f"        int64_t acc = bias + static_cast<int64_t>(raw[0]);\n"
            f"        for (const auto v : data) {{\n"
            f"            if (v > {k} && v < {k + 90}) {{\n"
            f"                acc += v;\n"
            f"            }} else if (v < 0 || v == {k}) {{\n"
            f"                acc -= 1;\n"
            f"            }}\n"
            f"        }}\n"
            f"        return acc;\n"
            f"    }}\n"
            f"}};\n\n"
        )
    parts.append(f"}} // namespace bench_{idx % 16:02d}\n")
    return "".join(parts)


def _gen_cpp_header(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"// C++ header fixture cpp_hdr_{idx:04d}.h\n",
        "#pragma once\n#include <cstdint>\n#include <string>\n#include <vector>\n\n",
        f"namespace hdr_{idx % 16:02d} {{\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 3) % len(WORDS)]
        k = rng.randint(1, 20)
        parts.append(
            f"/* Template policy {b} ({w1}) */\n"
            f"template <typename T>\n"
            f"class Policy_{idx}_{b} {{\n"
            f"public:\n"
            f"    std::vector<T> items;\n"
            f"    std::string label = \"{w1}_{idx}_{b}\";\n"
            f"    int64_t score(int64_t threshold) const {{\n"
            f"        int64_t total = {k};\n"
            f"        for (const auto &it : items) {{\n"
            f"            if (static_cast<int64_t>(it) > threshold) {{\n"
            f"                total += 1;\n"
            f"            }}\n"
            f"        }}\n"
            f"        return total;\n"
            f"    }}\n"
            f"}};\n\n"
        )
    parts.append(f"}} // namespace hdr_{idx % 16:02d}\n")
    return "".join(parts)


def _gen_html(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n"
        f"  <meta charset=\"utf-8\">\n  <title>Benchmark Page {idx}</title>\n"
        "  <!-- Multi-line HTML header comment\n"
        f"       page_id={idx}\n"
        "  -->\n</head>\n<body>\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 4) % len(WORDS)]
        k = rng.randint(10, 99)
        parts.append(
            f"  <!-- Section {b}: {w1} -->\n"
            f'  <section id="sec-{idx}-{b}" data-info="<!-- not a comment -->">\n'
            f"    <h2>Module {w1} #{b}</h2>\n"
            f"    <p>Deterministic synthetic page content for entry {idx}-{b} (code {k}).</p>\n"
            f"    <ul>\n"
            f"      <li>Item A: {w1}-primary</li><!-- trailing comment -->\n"
            f"      <li>Item B: {w1}-secondary</li>\n"
            f"      <li>Item C: {w1}-fallback</li>\n"
            f"    </ul>\n"
            f"  </section>\n\n"
        )
    parts.append("</body>\n</html>\n")
    return "".join(parts)


def _gen_css(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [
        f"/* Stylesheet fixture css_{idx:04d}.css\n"
        " * Multi-line CSS comment block.\n */\n\n",
    ]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 5) % len(WORDS)]
        pad = rng.randint(4, 24)
        parts.append(
            f"/* Rule group {b} for {w1} */\n"
            f".panel-{idx}-{b}-{w1} {{\n"
            f"  display: grid;\n"
            f"  grid-template-columns: repeat(3, minmax(0, 1fr));\n"
            f"  padding: {pad}px {pad + 4}px;\n"
            f"  margin: 0 auto;\n"
            f'  content: "/* not a comment in css string */";\n'
            f"  border: 1px solid #334155;\n"
            f"  background-color: #0f172a;\n"
            f"  color: #e2e8f0;\n"
            f"}}\n\n"
        )
    return "".join(parts)


def _gen_json(idx: int, rng: random.Random, blocks: int) -> str:
    entries = []
    for b in range(blocks):
        w1 = WORDS[(idx + b * 3) % len(WORDS)]
        w2 = WORDS[(idx + b * 7) % len(WORDS)]
        entries.append(
            {
                "id": idx * 100 + b,
                "name": f"{w1}_{w2}_{b}",
                "enabled": (b % 2 == 0),
                "weight": rng.randint(1, 1000),
                "tags": [w1, w2, f"bucket-{b % 8}"],
                "thresholds": {"warn": b * 10, "crit": b * 25 + 5},
            }
        )
    return json.dumps({"module": f"cfg_{idx:04d}", "version": 2, "entries": entries}, indent=2) + "\n"


def _gen_md(idx: int, rng: random.Random, blocks: int) -> str:
    parts = [f"# Documentation Section {idx:04d}\n\n"]
    for b in range(blocks):
        w1 = WORDS[(idx + b * 2) % len(WORDS)]
        w2 = WORDS[(idx + b * 9) % len(WORDS)]
        k = rng.randint(1, 999)
        parts.append(
            f"## {b + 1}. Component `{w1}` ({w2})\n\n"
            f"This deterministic benchmark specification describes subsystem `{w1}`\n"
            f"interacting with `{w2}` using budget parameter `{k}`.\n\n"
            f"- Throughput target: `{k * 10}` ops/sec\n"
            f"- Memory ceiling: `{k % 64 + 8}` MiB\n"
            f"- Integrity mode: strict byte-for-byte parity\n\n"
            f"```text\n"
            f"pipeline.{w1}.route({w2}, budget={k})\n"
            f"```\n\n"
        )
    return "".join(parts)


# Target ~11-12 KiB per file across all 11 languages (~68-74 MiB for 6,000 files)
GENERATORS = {
    "go": ("services", ".go", _gen_go, 22),
    "rust": ("crates", ".rs", _gen_rust, 19),
    "js": ("packages/js", ".js", _gen_js, 24),
    "ts": ("packages/ts", ".ts", _gen_ts, 24),
    "py": ("packages/py", ".py", _gen_py, 26),
    "c": ("libs/c", ".c", _gen_c, 22),
    "c_h": ("libs/c/include", ".h", _gen_c_header, 30),
    "cpp": ("libs/cpp", ".cpp", _gen_cpp, 24),
    "cpp_h": ("libs/cpp/include", ".h", _gen_cpp_header, 28),
    "html": ("web/pages", ".html", _gen_html, 26),
    "css": ("web/styles", ".css", _gen_css, 36),
    "json": ("config", ".json", _gen_json, 36),
    "md": ("docs", ".md", _gen_md, 34),
}


def allocate_counts(total_files: int) -> list[tuple[str, int]]:
    base_total = sum(w for _, w in LANG_WEIGHTS)
    counts: list[tuple[str, int]] = []
    assigned = 0
    for lang, weight in LANG_WEIGHTS:
        n = (total_files * weight) // base_total
        counts.append((lang, n))
        assigned += n
    rem = total_files - assigned
    for i in range(rem):
        lang, n = counts[i % len(counts)]
        counts[i % len(counts)] = (lang, n + 1)
    return counts


def generate_large_corpus(out_dir: Path, total_files: int = DEFAULT_FILES) -> dict[str, object]:
    """Generate the large multi-language corpus into out_dir cleanly."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)

    # Root .gitignore + nested .gitignore rules
    root_gitignore = (
        "# Ignored build artifacts\n"
        "build/\n"
        "dist/\n"
        "node_modules/\n"
        "target/\n"
        "*.generated.tmp.js\n"
    )
    (out_dir / ".gitignore").write_bytes(root_gitignore.encode("utf-8"))

    nested_gitignore_dir = out_dir / "packages" / "py"
    nested_gitignore_dir.mkdir(parents=True, exist_ok=True)
    (nested_gitignore_dir / ".gitignore").write_bytes(
        b"*.skip.py\n!keep_negated.skip.py\n"
    )

    # Pre-generate deterministic duplicate payloads (1 per major code language, ~5% duplicate rate)
    dup_offsets = {"go": 101, "js": 202, "py": 303, "rust": 404, "ts": 505}
    dup_payloads: dict[str, bytes] = {}
    for lang, off in dup_offsets.items():
        _, _, fn, blocks = GENERATORS[lang]
        dup_payloads[lang] = fn(90000 + off, random.Random(SEED + off), blocks).encode("utf-8")

    counts = allocate_counts(total_files)
    manifest_hash = hashlib.sha256()

    countable_files = 0
    countable_bytes = 0
    duplicate_files = 0
    per_kind_counts: dict[str, int] = {}

    # 1 extra rescued negated file inside packages/py/ (accounted within py count if py > 0)
    for lang, n_files in counts:
        base_dir, ext, gen_fn, blocks = GENERATORS[lang]
        per_kind_counts[lang] = n_files
        for i in range(n_files):
            shard = f"mod_{i % 20:02d}"
            sub = f"sub_{(i // 20) % 5:02d}"
            if lang == "py" and i == 0:
                rel = Path("packages/py/keep_negated.skip.py")
            else:
                rel = Path(base_dir) / shard / sub / f"{lang}_{i:04d}{ext}"

            if lang in dup_payloads and i > 0 and (i % 20 == 0):
                payload = dup_payloads[lang]
                duplicate_files += 1
            else:
                # Slight deterministic block variation (+/- 2 blocks) for realistic size variance
                b_var = max(4, blocks + rng.randint(-2, 2))
                payload = gen_fn(i, rng, b_var).encode("utf-8")

            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)

            countable_files += 1
            countable_bytes += len(payload)
            manifest_hash.update(f"{rel.as_posix()}\t{len(payload)}\n".encode("utf-8"))

    # Ignored files across build/, dist/, node_modules/, target/, and *.skip.py / *.generated.tmp.js
    ignored_files = 0
    ignored_bytes = 0
    ignored_dirs = ("build", "dist", "node_modules/fake_pkg", "target/release")
    noise = ("// ignored build artifact line\n" "const x = 1 + 2;\n") * 200
    noise_bytes = noise.encode("utf-8")
    for d in ignored_dirs:
        dpath = out_dir / d
        dpath.mkdir(parents=True, exist_ok=True)
        for j in range(25):
            ext = ".js" if "node_modules" in d or d == "dist" else ".rs" if "target" in d else ".c"
            fpath = dpath / f"artifact_{j:03d}{ext}"
            fpath.write_bytes(noise_bytes)
            ignored_files += 1
            ignored_bytes += len(noise_bytes)

    for j in range(10):
        fpath = out_dir / "packages" / "js" / f"scratch_{j:02d}.generated.tmp.js"
        fpath.parent.mkdir(parents=True, exist_ok=True)
        fpath.write_bytes(noise_bytes)
        ignored_files += 1
        ignored_bytes += len(noise_bytes)

        py_skip = out_dir / "packages" / "py" / f"ignored_{j:02d}.skip.py"
        py_skip.write_bytes(b"# ignored by nested .gitignore\nx = 1\n" * 40)
        ignored_files += 1
        ignored_bytes += len(b"# ignored by nested .gitignore\nx = 1\n" * 40)

    return {
        "seed": SEED,
        "countable_files": countable_files,
        "countable_bytes": countable_bytes,
        "countable_mib": round(countable_bytes / (1024 * 1024), 2),
        "duplicate_files": duplicate_files,
        "ignored_files": ignored_files,
        "ignored_bytes": ignored_bytes,
        "gitignore_files": 2,
        "per_kind_counts": per_kind_counts,
        "manifest_sha256": manifest_hash.hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic ~6,000-file multi-language benchmark corpus.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("/tmp/scc-blood-large-6k"),
        help="Output directory (default: /tmp/scc-blood-large-6k)",
    )
    parser.add_argument(
        "--files",
        type=int,
        default=DEFAULT_FILES,
        help=f"Number of countable source files (default: {DEFAULT_FILES})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print generation stats as JSON.",
    )
    args = parser.parse_args()

    stats = generate_large_corpus(args.out, total_files=args.files)
    if args.json:
        print(json.dumps(stats, indent=2))
    else:
        print(
            f"Generated {stats['countable_files']} countable files ({stats['countable_mib']} MiB, "
            f"{stats['duplicate_files']} exact duplicates) + {stats['ignored_files']} ignored files "
            f"in {args.out} [manifest:{str(stats['manifest_sha256'])[:16]}]"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
