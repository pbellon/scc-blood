#!/usr/bin/env python3
"""Differential E2E Parity Oracle & Verifier for scc-blood vs boyter/scc (scc-go).

Python 3 stdlib only.

Modes:
    --generate [--oracle BIN]     Generate pinned baselines under bench/baselines/
    --verify BIN [--case ID ...]  Run BIN against all baselines and report exact diffs
    --list                        List all test cases in the parity matrix
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import difflib
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
DEFAULT_ORACLE = BENCH_DIR / "bin" / "scc-go"
BASELINES_DIR = BENCH_DIR / "baselines"

FLOAT_REL_TOL = 1e-9
FLOAT_ABS_TOL = 1e-12
COST_ABS_TOL = 1e-9

SUMMARY_INT_OR_STR_FIELDS = (
    "Name",
    "Bytes",
    "CodeBytes",
    "Lines",
    "Code",
    "Comment",
    "Blank",
    "Complexity",
    "Cognitive",
    "Count",
    "ULOC",
)

SUMMARY_FLOAT_FIELDS = (
    "WeightedComplexity",
    "CodePercent",
    "CommentPercent",
    "BlankPercent",
    "LinePercent",
    "ComplexityPercent",
    "BytePercent",
    "FilePercent",
)

FILE_EXACT_FIELDS = (
    "Language",
    "Filename",
    "Extension",
    "Location",
    "Symlocation",
    "Bytes",
    "Lines",
    "Code",
    "Comment",
    "Blank",
    "Complexity",
    "Cognitive",
    "Binary",
    "Minified",
    "Generated",
    "EndPoint",
    "Uloc",
)

FILE_FLOAT_FIELDS = ("WeightedComplexity",)

JSON2_FLOAT_FIELDS = (
    "estimatedCost",
    "estimatedScheduleMonths",
    "estimatedPeople",
    "estimatedLLMCost",
    "estimatedLLMInputTokens",
    "estimatedLLMOutputTokens",
    "estimatedLLMGenerationSeconds",
    "estimatedLLMReviewHours",
    "estimatedLLMAverageComplexityMultiplier",
    "estimatedLLMCycles",
)

CLOC_ELAPSED_RE = re.compile(r"^(\s*elapsed_seconds:\s*)([^\s]+)\s*$")
CLOC_RATE_RE = re.compile(r"^(\s*(?:files_per_second|lines_per_second):\s*)([^\s]+)\s*$")
SQL_METADATA_RE = re.compile(
    r"^insert into metadata values\("
    r"'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', "
    r"'((?:[^']|'')*)', "
    r"([0-9.eE+-]+), "
    r"([0-9.eE+-]+), "
    r"([0-9.eE+-]+), "
    r"([0-9.eE+-]+)\);$"
)


@dataclasses.dataclass(frozen=True)
class TestCase:
    case_id: str
    args: tuple[str, ...]
    kind: str  # "json", "json2", "text", "csv_byfile", "csv_stream", "cloc_yaml", "sql", "error_exit"
    description: str
    dedup_nondeterministic: bool = False


def build_test_matrix() -> list[TestCase]:
    """Return the pinned differential parity test matrix."""
    return [
        # ------------------------------------------------------------------
        # 1. Synthetic edge-case corpus (bench/corpus_edge)
        # ------------------------------------------------------------------
        TestCase(
            case_id="edge_byfile_json",
            args=("--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: full per-file JSON parity (default flags, incl. hidden files)",
        ),
        TestCase(
            case_id="edge_json2",
            args=("--format", "json2", "bench/corpus_edge"),
            kind="json2",
            description="Edge corpus: json2 summary + COCOMO estimates",
        ),
        TestCase(
            case_id="edge_json2_locomo",
            args=("--format", "json2", "--locomo", "bench/corpus_edge"),
            kind="json2",
            description="Edge corpus: json2 summary + COCOMO + LOCOMO estimates",
        ),
        TestCase(
            case_id="edge_tabular",
            args=("--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: piped tabular output (COCOMO + size)",
        ),
        TestCase(
            case_id="edge_tabular_ci",
            args=("--format", "tabular", "--ci", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: ASCII CI tabular output",
        ),
        TestCase(
            case_id="edge_wide",
            args=("--format", "wide", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: wide tabular output",
        ),
        TestCase(
            case_id="edge_csv",
            args=("--format", "csv", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: CSV language summary",
        ),
        TestCase(
            case_id="edge_csv_byfile_name",
            args=("--format", "csv", "--by-file", "--sort", "name", "bench/corpus_edge"),
            kind="csv_byfile",
            description="Edge corpus: CSV per-file sorted by name",
        ),
        TestCase(
            case_id="edge_no_duplicates_json",
            args=("--no-duplicates", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --no-duplicates (-d) language summary",
        ),
        TestCase(
            case_id="edge_no_duplicates_byfile_json",
            args=("--no-duplicates", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --no-duplicates (-d) per-file (dedup survivor canonicalized)",
            dedup_nondeterministic=True,
        ),
        TestCase(
            case_id="edge_no_complexity_tabular",
            args=("--no-complexity", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --no-complexity tabular layout",
        ),
        TestCase(
            case_id="edge_no_complexity_json",
            args=("--no-complexity", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --no-complexity per-file JSON",
        ),
        TestCase(
            case_id="edge_no_cocomo_tabular",
            args=("--no-cocomo", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --no-cocomo tabular output",
        ),
        TestCase(
            case_id="edge_uloc_dryness_tabular",
            args=("--uloc", "--dryness", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --uloc + --dryness tabular output",
        ),
        TestCase(
            case_id="edge_uloc_json",
            args=("--uloc", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --uloc per-file and per-language ULOC counts",
        ),
        TestCase(
            case_id="edge_no_gitignore_json",
            args=("--no-gitignore", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --no-gitignore disables nested .gitignore rules",
        ),
        TestCase(
            case_id="edge_no_ignore_all_json",
            args=(
                "--no-gitignore",
                "--no-ignore",
                "--no-scc-ignore",
                "--count-ignore",
                "--by-file",
                "--format",
                "json",
                "bench/corpus_edge",
            ),
            kind="json",
            description="Edge corpus: disable all ignore files and count ignore files themselves",
        ),
        TestCase(
            case_id="edge_exclude_dir_json",
            args=("--exclude-dir", "excluded_me", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --exclude-dir excluded_me",
        ),
        TestCase(
            case_id="edge_include_ext_json",
            args=("--include-ext", "py,rs", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --include-ext py,rs",
        ),
        TestCase(
            case_id="edge_exclude_ext_json",
            args=("--exclude-ext", "py,go", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --exclude-ext py,go",
        ),
        TestCase(
            case_id="edge_binary_flag_json",
            args=("--binary", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --binary disables NUL-byte binary filtering",
        ),
        TestCase(
            case_id="edge_min_gen_json",
            args=("--min-gen", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --min-gen minified and generated detection",
        ),
        TestCase(
            case_id="edge_sort_name_tabular",
            args=("--sort", "name", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --sort name tabular",
        ),
        TestCase(
            case_id="edge_sort_lines_tabular",
            args=("--sort", "lines", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --sort lines tabular",
        ),
        TestCase(
            case_id="edge_sort_code_tabular",
            args=("--sort", "code", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --sort code tabular",
        ),
        TestCase(
            case_id="edge_count_unsupported_json",
            args=("--count-unsupported", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --count-unsupported includes unrecognized extensions as Unknown",
        ),
        # ------------------------------------------------------------------
        # 2. Custom languages, core metrics, extra formatters & CLI modes
        # ------------------------------------------------------------------
        TestCase(
            case_id="edge_languages_file_json",
            args=(
                "--languages-file",
                "bench/custom_languages.json",
                "--by-file",
                "--format",
                "json",
                "bench/corpus_edge",
            ),
            kind="json",
            description="Edge corpus: --languages-file custom extension override + comment syntax",
        ),
        TestCase(
            case_id="edge_cognitive_json",
            args=("--cognitive", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --cognitive nesting-weighted complexity per-file JSON",
        ),
        TestCase(
            case_id="edge_cognitive_wide",
            args=("--cognitive", "--format", "wide", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --cognitive wide tabular layout",
        ),
        TestCase(
            case_id="edge_ignore_header_comments_json",
            args=("--ignore-header-comments", "--by-file", "--format", "json", "bench/corpus_edge"),
            kind="json",
            description="Edge corpus: --ignore-header-comments omits leading comment-only lines",
        ),
        TestCase(
            case_id="edge_no_large_limits_json",
            args=(
                "--no-large",
                "--large-line-count",
                "15",
                "--large-byte-count",
                "450",
                "--by-file",
                "--format",
                "json",
                "bench/corpus_edge",
            ),
            kind="json",
            description="Edge corpus: --no-large with --large-line-count and --large-byte-count",
        ),
        TestCase(
            case_id="edge_cocomo_semidetached_tabular",
            args=("--cocomo-project-type", "semi-detached", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --cocomo-project-type semi-detached",
        ),
        TestCase(
            case_id="edge_cocomo_embedded_tabular",
            args=("--cocomo-project-type", "embedded", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --cocomo-project-type embedded",
        ),
        TestCase(
            case_id="edge_size_unit_binary_tabular",
            args=("--size-unit", "binary", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --size-unit binary (IEC 1024^2 megabytes)",
        ),
        TestCase(
            case_id="edge_size_unit_iec_tabular",
            args=("--size-unit", "iec", "--format", "tabular", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --size-unit iec (bug-for-bug fallback to SI in scc)",
        ),
        TestCase(
            case_id="edge_cloc_yaml",
            args=("--format", "cloc-yaml", "bench/corpus_edge"),
            kind="cloc_yaml",
            description="Edge corpus: --format cloc-yaml (timing lines normalized)",
        ),
        TestCase(
            case_id="edge_html",
            args=("--format", "html", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --format html full document",
        ),
        TestCase(
            case_id="edge_html_table",
            args=("--format", "html-table", "bench/corpus_edge"),
            kind="text",
            description="Edge corpus: --format html-table fragment",
        ),
        TestCase(
            case_id="edge_sql",
            args=("--format", "sql", "bench/corpus_edge"),
            kind="sql",
            description="Edge corpus: --format sql (rows sorted, timestamp/elapsed normalized)",
        ),
        TestCase(
            case_id="edge_csv_stream",
            args=("--format", "csv-stream", "bench/corpus_edge"),
            kind="csv_stream",
            description="Edge corpus: --format csv-stream (header exact, data rows sorted)",
        ),
        TestCase(
            case_id="cli_languages_list",
            args=("--languages",),
            kind="text",
            description="CLI: --languages exact 382 upstream languages + Blood (blood)",
        ),
        TestCase(
            case_id="cli_single_file_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/oneline.py"),
            kind="json",
            description="CLI: single file path argument",
        ),
        TestCase(
            case_id="cli_multi_paths_json",
            args=(
                "--by-file",
                "--format",
                "json",
                "ref/scc/examples/oneline.py",
                "ref/scc/examples/twolines.py",
                "ref/scc/examples/complexity",
            ),
            kind="json",
            description="CLI: mixed multiple file + directory path arguments",
        ),
        TestCase(
            case_id="cli_version",
            args=("--version",),
            kind="text",
            description="CLI: --version exact output",
        ),
        TestCase(
            case_id="cli_invalid_flag",
            args=("--definitely-not-a-real-scc-flag",),
            kind="error_exit",
            description="CLI: unknown flag exits non-zero with diagnostic message",
        ),
        TestCase(
            case_id="cli_nonexistent_path",
            args=("bench/does_not_exist_xyz",),
            kind="error_exit",
            description="CLI: nonexistent target path exits non-zero with diagnostic message",
        ),
        # ------------------------------------------------------------------
        # 3. ref/scc/examples/ (overall + key subdirectories)
        # ------------------------------------------------------------------
        TestCase(
            case_id="examples_all_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples"),
            kind="json",
            description="ref/scc/examples overall: full per-file JSON",
        ),
        TestCase(
            case_id="examples_all_tabular",
            args=("--format", "tabular", "ref/scc/examples"),
            kind="text",
            description="ref/scc/examples overall: tabular summary",
        ),
        TestCase(
            case_id="examples_language_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/language"),
            kind="json",
            description="ref/scc/examples/language: multi-language per-file JSON",
        ),
        TestCase(
            case_id="examples_linejudge_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/linejudge"),
            kind="json",
            description="ref/scc/examples/linejudge: JS/TS regex-literal and Rust char-literal parity",
        ),
        TestCase(
            case_id="examples_complexity_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/complexity"),
            kind="json",
            description="ref/scc/examples/complexity: complexity counting fixtures",
        ),
        TestCase(
            case_id="examples_countas_byfile_json",
            args=("--count-as", "jsp:html,new:java", "--by-file", "--format", "json", "ref/scc/examples/countas"),
            kind="json",
            description="ref/scc/examples/countas: --count-as extension mapping",
        ),
        TestCase(
            case_id="examples_countaspattern_byfile_json",
            args=(
                "--count-as-pattern",
                "*_spec.rb:Ruby Spec:Ruby",
                "--by-file",
                "--format",
                "json",
                "ref/scc/examples/countaspattern",
            ),
            kind="json",
            description="ref/scc/examples/countaspattern: --count-as-pattern glob category",
        ),
        TestCase(
            case_id="examples_remap_unknown_byfile_json",
            args=(
                "--remap-unknown",
                "-*- C++ -*-:C Header",
                "--by-file",
                "--format",
                "json",
                "ref/scc/examples/remap",
            ),
            kind="json",
            description="ref/scc/examples/remap: --remap-unknown remaps only unknown files",
        ),
        TestCase(
            case_id="examples_remap_all_byfile_json",
            args=(
                "--remap-all",
                "-*- C++ -*-:C Header",
                "--by-file",
                "--format",
                "json",
                "ref/scc/examples/remap",
            ),
            kind="json",
            description="ref/scc/examples/remap: --remap-all remaps known and unknown files",
        ),
        TestCase(
            case_id="examples_duplicates_dedup_json",
            args=("--no-duplicates", "--format", "json", "ref/scc/examples/duplicates"),
            kind="json",
            description="ref/scc/examples/duplicates: --no-duplicates summary",
        ),
        TestCase(
            case_id="examples_duplicates_dedup_byfile_json",
            args=("--no-duplicates", "--by-file", "--format", "json", "ref/scc/examples/duplicates"),
            kind="json",
            description="ref/scc/examples/duplicates: --no-duplicates per-file (dedup canonicalized)",
            dedup_nondeterministic=True,
        ),
        TestCase(
            case_id="examples_duplicates_dryness_tabular",
            args=("--dryness", "--format", "tabular", "ref/scc/examples/duplicates"),
            kind="text",
            description="ref/scc/examples/duplicates: --dryness tabular output",
        ),
        TestCase(
            case_id="examples_min_gen_json",
            args=(
                "--min-gen",
                "--by-file",
                "--format",
                "json",
                "ref/scc/examples/minified",
                "ref/scc/examples/generated",
            ),
            kind="json",
            description="ref/scc/examples/{minified,generated}: --min-gen per-file JSON",
        ),
        TestCase(
            case_id="examples_shared_ext_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/shared_extension"),
            kind="json",
            description="ref/scc/examples/shared_extension: heuristic disambiguation per-file JSON",
        ),
        TestCase(
            case_id="examples_encoding_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc/examples/encoding"),
            kind="json",
            description="ref/scc/examples/encoding: UTF-8/UTF-16 BOM encoding per-file JSON",
        ),
        TestCase(
            case_id="examples_issues_unicode_tabular_byfile",
            args=(
                "--by-file",
                "--sort",
                "name",
                "--format",
                "tabular",
                "ref/scc/examples/issue214",
            ),
            kind="text",
            description="ref/scc/examples/issue214: Unicode East-Asian width trim/pad in tabular --by-file",
        ),
        # ------------------------------------------------------------------
        # 4. ref/scc/ itself (real multi-language ~200+ file repo)
        # ------------------------------------------------------------------
        TestCase(
            case_id="refscc_byfile_json",
            args=("--by-file", "--format", "json", "ref/scc"),
            kind="json",
            description="ref/scc repo: full per-file JSON (~200+ files, respects .gitignore/.ignore/.sccignore)",
        ),
        TestCase(
            case_id="refscc_json2",
            args=("--format", "json2", "ref/scc"),
            kind="json2",
            description="ref/scc repo: json2 summary + COCOMO",
        ),
        TestCase(
            case_id="refscc_tabular",
            args=("--format", "tabular", "ref/scc"),
            kind="text",
            description="ref/scc repo: tabular summary",
        ),
        TestCase(
            case_id="refscc_wide",
            args=("--format", "wide", "ref/scc"),
            kind="text",
            description="ref/scc repo: wide tabular summary",
        ),
        TestCase(
            case_id="refscc_csv",
            args=("--format", "csv", "ref/scc"),
            kind="text",
            description="ref/scc repo: CSV language summary",
        ),
        TestCase(
            case_id="refscc_sort_code_tabular",
            args=("--sort", "code", "--format", "tabular", "ref/scc"),
            kind="text",
            description="ref/scc repo: --sort code tabular summary",
        ),
    ]


def pinned_env() -> dict[str, str]:
    """Deterministic execution environment matching scc's locale expectations."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": "en_US.UTF-8",
        "LC_ALL": "en_US.UTF-8",
    }
    if "HOME" in os.environ:
        env["HOME"] = os.environ["HOME"]
    return env


def run_binary(binary: Path, args: tuple[str, ...]) -> tuple[int, str, str]:
    proc = subprocess.run(
        [str(binary), *args],
        cwd=str(REPO_ROOT),
        env=pinned_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def file_sha256(rel_location: str) -> str:
    p = REPO_ROOT / rel_location
    if not p.is_file():
        return f"<missing:{rel_location}>"
    return hashlib.sha256(p.read_bytes()).hexdigest()


def normalize_file_job(job: dict[str, Any]) -> dict[str, Any]:
    out = dict(job)
    if isinstance(out.get("PossibleLanguages"), list):
        out["PossibleLanguages"] = sorted(out["PossibleLanguages"])
    return out


def normalize_language_summaries(
    summaries: list[dict[str, Any]], *, dedup_nondeterministic: bool
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for entry in summaries:
        item = dict(entry)
        files = item.get("Files")
        if isinstance(files, list):
            norm_files = [normalize_file_job(f) for f in files]
            if dedup_nondeterministic:
                norm_files.sort(
                    key=lambda f: (
                        f.get("Language", ""),
                        file_sha256(f.get("Location", "")),
                        f.get("Bytes", 0),
                        f.get("Lines", 0),
                        f.get("Location", ""),
                    )
                )
            else:
                norm_files.sort(
                    key=lambda f: (
                        f.get("Location", ""),
                        f.get("Language", ""),
                        f.get("Filename", ""),
                    )
                )
            item["Files"] = norm_files
        normalized.append(item)
    return normalized


def floats_equal(a: Any, b: Any, *, rel_tol: float = FLOAT_REL_TOL, abs_tol: float = FLOAT_ABS_TOL) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return False
    if math.isnan(a) or math.isnan(b):
        return False
    return math.isclose(float(a), float(b), rel_tol=rel_tol, abs_tol=abs_tol)


def dedup_fingerprint(job: dict[str, Any]) -> tuple[Any, ...]:
    """Strict fingerprint for a surviving FileJob under --no-duplicates --by-file."""
    return (
        job.get("Language"),
        job.get("Extension"),
        tuple(sorted(job.get("PossibleLanguages") or [])),
        file_sha256(str(job.get("Location", ""))),
        job.get("Bytes"),
        job.get("Lines"),
        job.get("Code"),
        job.get("Comment"),
        job.get("Blank"),
        job.get("Complexity"),
        job.get("Cognitive"),
        round(float(job.get("WeightedComplexity", 0.0)), 9),
        job.get("Binary"),
        job.get("Minified"),
        job.get("Generated"),
        job.get("EndPoint"),
        job.get("Uloc"),
    )


def compare_file_jobs(
    lang_name: str,
    expected_files: Any,
    actual_files: Any,
    *,
    dedup_nondeterministic: bool,
    max_diffs: int,
) -> list[str]:
    diffs: list[str] = []

    if expected_files is None and actual_files is None:
        return diffs
    if not isinstance(expected_files, list) or not isinstance(actual_files, list):
        return [
            f"[{lang_name}] Files type mismatch: expected={type(expected_files).__name__} actual={type(actual_files).__name__}"
        ]

    if len(expected_files) != len(actual_files):
        diffs.append(
            f"[{lang_name}] Files count mismatch: expected={len(expected_files)} actual={len(actual_files)}"
        )

    if dedup_nondeterministic:
        exp_fps = sorted(dedup_fingerprint(f) for f in expected_files)
        act_fps = sorted(dedup_fingerprint(f) for f in actual_files)
        if exp_fps != act_fps:
            exp_set = set(exp_fps)
            act_set = set(act_fps)
            for missing in sorted(exp_set - act_set)[:max_diffs]:
                diffs.append(f"[{lang_name}] [DEDUP MISSING] {missing}")
            for extra in sorted(act_set - exp_set)[:max_diffs]:
                diffs.append(f"[{lang_name}] [DEDUP EXTRA] {extra}")
            if not diffs:
                diffs.append(f"[{lang_name}] [DEDUP MULTIPLICITY MISMATCH]")
        return diffs

    exp_map = {f.get("Location", ""): normalize_file_job(f) for f in expected_files}
    act_map = {f.get("Location", ""): normalize_file_job(f) for f in actual_files}

    if len(exp_map) != len(expected_files) or len(act_map) != len(actual_files):
        diffs.append(f"[{lang_name}] duplicate Location key encountered inside Files array")

    missing_locs = sorted(set(exp_map) - set(act_map))
    extra_locs = sorted(set(act_map) - set(exp_map))

    for loc in missing_locs[:max_diffs]:
        diffs.append(f"[{lang_name}] MISSING FILE: {loc}")
    if len(missing_locs) > max_diffs:
        diffs.append(f"[{lang_name}] ... and {len(missing_locs) - max_diffs} more missing files")

    for loc in extra_locs[:max_diffs]:
        diffs.append(f"[{lang_name}] EXTRA FILE: {loc}")
    if len(extra_locs) > max_diffs:
        diffs.append(f"[{lang_name}] ... and {len(extra_locs) - max_diffs} more extra files")

    file_diff_count = 0
    for loc in sorted(set(exp_map) & set(act_map)):
        ef = exp_map[loc]
        af = act_map[loc]
        field_diffs: list[str] = []

        exp_keys = set(ef.keys())
        act_keys = set(af.keys())
        if exp_keys != act_keys:
            field_diffs.append(
                f"keys(missing={sorted(exp_keys - act_keys)}, extra={sorted(act_keys - exp_keys)})"
            )

        for key in FILE_EXACT_FIELDS:
            if key in ef or key in af:
                if ef.get(key) != af.get(key):
                    field_diffs.append(f"{key}: exp={ef.get(key)!r} act={af.get(key)!r}")

        if ef.get("PossibleLanguages") != af.get("PossibleLanguages"):
            field_diffs.append(
                f"PossibleLanguages: exp={ef.get('PossibleLanguages')!r} act={af.get('PossibleLanguages')!r}"
            )

        for key in FILE_FLOAT_FIELDS:
            if key in ef or key in af:
                if not floats_equal(ef.get(key), af.get(key)):
                    field_diffs.append(f"{key}: exp={ef.get(key)!r} act={af.get(key)!r}")

        if field_diffs:
            file_diff_count += 1
            if file_diff_count <= max_diffs:
                diffs.append(f"[{lang_name}] FILE DIFF {loc}: " + "; ".join(field_diffs))

    if file_diff_count > max_diffs:
        diffs.append(f"[{lang_name}] ... and {file_diff_count - max_diffs} more mismatched files")

    return diffs


def compare_language_summaries(
    expected: Any,
    actual: Any,
    *,
    dedup_nondeterministic: bool,
    max_diffs: int,
) -> list[str]:
    diffs: list[str] = []
    if not isinstance(expected, list) or not isinstance(actual, list):
        return [f"Top-level JSON type mismatch: expected list, got {type(actual).__name__}"]

    exp_names = [x.get("Name") for x in expected]
    act_names = [x.get("Name") for x in actual]

    if exp_names != act_names:
        missing = sorted(set(exp_names) - set(act_names))
        extra = sorted(set(act_names) - set(exp_names))
        diffs.append(
            f"Language list/order mismatch: expected={exp_names!r} actual={act_names!r} "
            f"(missing={missing}, extra={extra})"
        )

    exp_by_name = {x.get("Name"): x for x in expected}
    act_by_name = {x.get("Name"): x for x in actual}

    for name in exp_names:
        if name not in act_by_name:
            continue
        es = exp_by_name[name]
        as_ = act_by_name[name]

        exp_keys = set(es.keys())
        act_keys = set(as_.keys())
        if exp_keys != act_keys:
            diffs.append(
                f"[{name}] summary keys mismatch: missing={sorted(exp_keys - act_keys)} extra={sorted(act_keys - exp_keys)}"
            )

        scalar_diffs: list[str] = []
        for key in SUMMARY_INT_OR_STR_FIELDS:
            if key in es or key in as_:
                if es.get(key) != as_.get(key):
                    scalar_diffs.append(f"{key}: exp={es.get(key)!r} act={as_.get(key)!r}")
        for key in SUMMARY_FLOAT_FIELDS:
            if key in es or key in as_:
                if not floats_equal(es.get(key), as_.get(key)):
                    scalar_diffs.append(f"{key}: exp={es.get(key)!r} act={as_.get(key)!r}")
        if (es.get("LineLength") or None) != (as_.get("LineLength") or None):
            e_ll = sorted(es["LineLength"]) if isinstance(es.get("LineLength"), list) else es.get("LineLength")
            a_ll = sorted(as_["LineLength"]) if isinstance(as_.get("LineLength"), list) else as_.get("LineLength")
            if e_ll != a_ll:
                scalar_diffs.append(f"LineLength: exp={e_ll!r} act={a_ll!r}")

        if scalar_diffs:
            diffs.append(f"[{name}] SUMMARY DIFF: " + "; ".join(scalar_diffs))

        diffs.extend(
            compare_file_jobs(
                str(name),
                es.get("Files"),
                as_.get("Files"),
                dedup_nondeterministic=dedup_nondeterministic,
                max_diffs=max_diffs,
            )
        )

    return diffs


def compare_json2(
    expected: Any,
    actual: Any,
    *,
    dedup_nondeterministic: bool,
    max_diffs: int,
) -> list[str]:
    if not isinstance(expected, dict) or not isinstance(actual, dict):
        return [f"json2 type mismatch: expected dict, got {type(actual).__name__}"]

    diffs: list[str] = []
    exp_keys = set(expected.keys())
    act_keys = set(actual.keys())
    if exp_keys != act_keys:
        diffs.append(
            f"json2 top-level keys mismatch: missing={sorted(exp_keys - act_keys)} extra={sorted(act_keys - exp_keys)}"
        )

    for key in JSON2_FLOAT_FIELDS:
        if key in expected or key in actual:
            if not floats_equal(expected.get(key), actual.get(key), rel_tol=FLOAT_REL_TOL, abs_tol=COST_ABS_TOL):
                diffs.append(f"json2.{key}: exp={expected.get(key)!r} act={actual.get(key)!r}")

    if "estimatedLLMPreset" in expected or "estimatedLLMPreset" in actual:
        if expected.get("estimatedLLMPreset") != actual.get("estimatedLLMPreset"):
            diffs.append(
                f"json2.estimatedLLMPreset: exp={expected.get('estimatedLLMPreset')!r} act={actual.get('estimatedLLMPreset')!r}"
            )

    diffs.extend(
        compare_language_summaries(
            expected.get("languageSummary"),
            actual.get("languageSummary"),
            dedup_nondeterministic=dedup_nondeterministic,
            max_diffs=max_diffs,
        )
    )
    return diffs


def normalize_csv_byfile(text: str) -> str:
    """Canonicalize tie order on Filename (col 2) using Provider (col 1) in --format csv --by-file --sort name."""
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if len(rows) <= 1:
        return text
    header, body = rows[0], rows[1:]
    body.sort(key=lambda r: (r[2] if len(r) > 2 else "", r[1] if len(r) > 1 else ""))
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(body)
    return buf.getvalue()


def normalize_csv_stream(text: str) -> str:
    """Keep csv-stream header verbatim and sort parallel-arrival data rows."""
    lines = text.splitlines()
    if len(lines) <= 1:
        return text
    header, body = lines[0], sorted(lines[1:])
    trailing = "\n" if text.endswith("\n") else ""
    return "\n".join([header, *body]) + trailing


def is_yaml_rate_token(val: str) -> bool:
    low = val.lower()
    if low in (".inf", "+.inf", "inf", "+inf"):
        return True
    try:
        f = float(val)
        return not math.isnan(f) and f >= 0.0
    except ValueError:
        return False


def normalize_cloc_yaml(text: str) -> tuple[str, list[str]]:
    """Normalize only the 3 wall-clock timing/rate lines in cloc-yaml output."""
    errors: list[str] = []
    out_lines: list[str] = []
    seen_elapsed = False
    seen_rates = 0

    for line in text.splitlines(keepends=True):
        eol = "\n" if line.endswith("\n") else ""
        stripped = line.rstrip("\r\n")
        m_el = CLOC_ELAPSED_RE.match(stripped)
        if m_el:
            val = m_el.group(2)
            try:
                f = float(val)
                if math.isnan(f) or f < 0.0:
                    errors.append(f"invalid elapsed_seconds value: {val!r}")
            except ValueError:
                errors.append(f"non-numeric elapsed_seconds value: {val!r}")
            seen_elapsed = True
            out_lines.append(f"{m_el.group(1)}<ELAPSED>{eol}")
            continue

        m_rt = CLOC_RATE_RE.match(stripped)
        if m_rt:
            val = m_rt.group(2)
            if not is_yaml_rate_token(val):
                errors.append(f"invalid rate token in {stripped!r}")
            seen_rates += 1
            out_lines.append(f"{m_rt.group(1)}<RATE>{eol}")
            continue

        out_lines.append(line)

    if not seen_elapsed:
        errors.append("cloc-yaml missing elapsed_seconds header line")
    if seen_rates != 2:
        errors.append(f"cloc-yaml expected 2 rate lines (files_per_second, lines_per_second), saw {seen_rates}")

    return "".join(out_lines), errors


def normalize_sql(text: str) -> tuple[str, list[str]]:
    """Canonicalize SQL output: preserve exact DDL, sort `insert into t` rows, normalize timestamp & elapsed_s."""
    errors: list[str] = []
    lines = text.splitlines()
    ddl_lines: list[str] = []
    t_inserts: list[str] = []
    meta_lines: list[str] = []
    other_post_ddl: list[str] = []

    in_transactions = False
    begin_count = 0
    commit_count = 0

    for line in lines:
        if not in_transactions:
            if line == "begin transaction;":
                in_transactions = True
                begin_count += 1
            else:
                ddl_lines.append(line)
            continue

        if line == "begin transaction;":
            begin_count += 1
        elif line == "commit;":
            commit_count += 1
        elif line.startswith("insert into t values("):
            t_inserts.append(line)
        elif line.startswith("insert into metadata values("):
            m = SQL_METADATA_RE.match(line)
            if not m:
                errors.append(f"malformed SQL metadata insert: {line!r}")
                meta_lines.append(line)
            else:
                _ts, proj, elapsed_s, cost, sched, people = m.groups()
                try:
                    el_f = float(elapsed_s)
                    if math.isnan(el_f) or el_f < 0.0:
                        errors.append(f"invalid SQL metadata elapsed_s: {elapsed_s!r}")
                except ValueError:
                    errors.append(f"non-numeric SQL metadata elapsed_s: {elapsed_s!r}")
                meta_lines.append(
                    f"insert into metadata values('<TIMESTAMP>', '{proj}', <ELAPSED>, {cost}, {sched}, {people});"
                )
        else:
            other_post_ddl.append(line)

    if begin_count == 0 or begin_count != commit_count:
        errors.append(f"unbalanced SQL transactions: begin={begin_count}, commit={commit_count}")
    if len(meta_lines) != 1:
        errors.append(f"expected exactly 1 SQL metadata insert, saw {len(meta_lines)}")
    if other_post_ddl:
        errors.append(f"unexpected SQL lines in transaction block: {other_post_ddl[:5]!r}")

    t_inserts.sort()
    canonical_parts = [
        *ddl_lines,
        "begin transaction;",
        *t_inserts,
        "commit;",
        "begin transaction;",
        *meta_lines,
        "commit;",
    ]
    trailing = "\n" if text.endswith("\n") else ""
    return "\n".join(canonical_parts) + trailing, errors


def read_package_version() -> str:
    pkg_text = (REPO_ROOT / "package.blood").read_text(encoding="utf-8")
    m = re.search(r'^\s*version\s*:\s*"([^"]+)"', pkg_text, re.MULTILINE)
    if not m:
        raise ValueError("could not parse version from package.blood")
    return m.group(1)


def compare_cli_version(expected_text: str, actual: str) -> list[str]:
    prefix = "scc version "
    if not expected_text.startswith(prefix):
        return [f"unexpected cli_version baseline format: {expected_text!r}"]
    upstream = expected_text[len(prefix) :].strip()
    pkg_ver = read_package_version()
    want = f"scc-blood {pkg_ver} (scc {upstream} parity)\n"
    return compare_text(want, actual)


def compare_cli_languages_list(expected_text: str, actual: str) -> list[str]:
    needle = "Blood (blood)"
    lines = actual.splitlines()
    matches = [i for i, line in enumerate(lines) if line == needle]
    if len(matches) != 1:
        return [f"expected '{needle}' exactly once in --languages output, found {len(matches)}"]
    idx = matches[0]
    if idx == 0 or idx + 1 >= len(lines):
        return [f"'{needle}' found at unexpected boundary index {idx}"]
    prev_line = lines[idx - 1]
    next_line = lines[idx + 1]
    if prev_line.lower() > needle.lower() or next_line.lower() < needle.lower():
        return [f"'{needle}' out of sorted order between {prev_line!r} and {next_line!r}"]
    trailing = "\n" if actual.endswith("\n") else ""
    stripped = "\n".join(line for i, line in enumerate(lines) if i != idx) + trailing
    return compare_text(expected_text, stripped)


def compare_text(expected: str, actual: str, *, max_lines: int = 40) -> list[str]:
    if expected == actual:
        return []
    diff = list(
        difflib.unified_diff(
            expected.splitlines(keepends=True),
            actual.splitlines(keepends=True),
            fromfile="expected (scc-go)",
            tofile="actual",
            n=2,
        )
    )
    if len(diff) > max_lines:
        extra = len(diff) - max_lines
        diff = diff[:max_lines] + [f"... ({extra} more diff lines truncated)\n"]
    return ["".join(diff).rstrip("\n")]


def baseline_path_for(tc: TestCase) -> Path:
    ext = ".json" if tc.kind in ("json", "json2", "error_exit") else ".txt"
    return BASELINES_DIR / f"{tc.case_id}{ext}"


def do_generate(oracle: Path) -> int:
    if not oracle.is_file():
        print(f"ERROR: oracle binary not found: {oracle}", file=sys.stderr)
        return 2

    ver_rc, ver_out, ver_err = run_binary(oracle, ("--version",))
    if ver_rc != 0:
        print(f"ERROR: oracle --version failed (rc={ver_rc}): {ver_err}", file=sys.stderr)
        return 2
    oracle_version = ver_out.strip()

    BASELINES_DIR.mkdir(parents=True, exist_ok=True)
    matrix = build_test_matrix()
    expected_files = {baseline_path_for(tc).name for tc in matrix} | {"manifest.json"}
    for existing in BASELINES_DIR.iterdir():
        if existing.is_file() and existing.name not in expected_files:
            existing.unlink()

    manifest_cases: list[dict[str, Any]] = []
    t0 = time.monotonic()

    for tc in matrix:
        rc, stdout, stderr = run_binary(oracle, tc.args)
        out_path = baseline_path_for(tc)

        if tc.kind == "error_exit":
            if rc == 0:
                print(f"ERROR: [{tc.case_id}] expected non-zero exit from oracle, got 0", file=sys.stderr)
                return 1
            if not (stderr.strip() or stdout.strip()):
                print(f"ERROR: [{tc.case_id}] oracle exited {rc} with empty stdout+stderr", file=sys.stderr)
                return 1
            err_doc = {
                "expect_nonzero": True,
                "oracle_returncode": rc,
                "oracle_stdout_sample": stdout.strip().splitlines()[:3],
                "oracle_stderr_sample": stderr.strip().splitlines()[:3],
            }
            out_path.write_text(json.dumps(err_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            detail = f"rc={rc} (expected non-zero)"
        else:
            if rc != 0:
                print(f"ERROR: [{tc.case_id}] oracle exited {rc}\nstderr:\n{stderr}", file=sys.stderr)
                return 1

            if tc.kind == "json":
                parsed = json.loads(stdout)
                canonical = normalize_language_summaries(
                    parsed, dedup_nondeterministic=tc.dedup_nondeterministic
                )
                out_path.write_text(json.dumps(canonical, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                n_langs = len(canonical)
                n_files = sum(len(x.get("Files") or []) for x in canonical)
                detail = f"{n_langs} langs" + (f", {n_files} files" if n_files else "")
            elif tc.kind == "json2":
                parsed = json.loads(stdout)
                parsed["languageSummary"] = normalize_language_summaries(
                    parsed["languageSummary"], dedup_nondeterministic=tc.dedup_nondeterministic
                )
                out_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                detail = f"{len(parsed['languageSummary'])} langs, cost={parsed.get('estimatedCost', 0):.2f}"
            elif tc.kind == "csv_byfile":
                canonical_csv = normalize_csv_byfile(stdout)
                out_path.write_text(canonical_csv, encoding="utf-8")
                detail = f"{len(canonical_csv.splitlines()) - 1} file rows"
            elif tc.kind == "csv_stream":
                canonical_stream = normalize_csv_stream(stdout)
                out_path.write_text(canonical_stream, encoding="utf-8")
                detail = f"{len(canonical_stream.splitlines()) - 1} stream rows"
            elif tc.kind == "cloc_yaml":
                canonical_yaml, errs = normalize_cloc_yaml(stdout)
                if errs:
                    print(f"ERROR: [{tc.case_id}] cloc-yaml normalization failed: {errs}", file=sys.stderr)
                    return 1
                out_path.write_text(canonical_yaml, encoding="utf-8")
                detail = f"{len(canonical_yaml.splitlines())} lines (timing normalized)"
            elif tc.kind == "sql":
                canonical_sql, errs = normalize_sql(stdout)
                if errs:
                    print(f"ERROR: [{tc.case_id}] sql normalization failed: {errs}", file=sys.stderr)
                    return 1
                out_path.write_text(canonical_sql, encoding="utf-8")
                detail = f"{len(canonical_sql.splitlines())} lines (rows sorted, ts normalized)"
            else:
                out_path.write_text(stdout, encoding="utf-8")
                detail = f"{len(stdout.splitlines())} lines, {len(stdout.encode('utf-8'))}B"

        manifest_cases.append(
            {
                "case_id": tc.case_id,
                "args": list(tc.args),
                "kind": tc.kind,
                "description": tc.description,
                "dedup_nondeterministic": tc.dedup_nondeterministic,
                "baseline_file": out_path.name,
                "stderr_len": len(stderr),
            }
        )
        print(f"  [GEN] {tc.case_id:<40} ({detail})")

    manifest = {
        "oracle_version": oracle_version,
        "case_count": len(manifest_cases),
        "env": {"LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"},
        "cases": manifest_cases,
    }
    (BASELINES_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    elapsed = time.monotonic() - t0
    print(f"\nGenerated {len(manifest_cases)} baselines in {BASELINES_DIR} ({elapsed:.2f}s) using {oracle_version}")
    return 0


def do_verify(binary: Path, selected_cases: list[str] | None, max_diffs: int) -> int:
    if not binary.is_file():
        print(f"ERROR: target binary not found: {binary}", file=sys.stderr)
        return 2

    manifest_path = BASELINES_DIR / "manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR: baselines missing ({manifest_path}); run --generate first", file=sys.stderr)
        return 2

    matrix = build_test_matrix()
    if selected_cases:
        want = set(selected_cases)
        unknown = sorted(want - {tc.case_id for tc in matrix})
        if unknown:
            print(f"ERROR: unknown case id(s): {unknown}", file=sys.stderr)
            return 2
        matrix = [tc for tc in matrix if tc.case_id in want]

    passed = 0
    failed = 0
    t0 = time.monotonic()

    for tc in matrix:
        bpath = baseline_path_for(tc)
        if not bpath.is_file():
            print(f"FAIL  {tc.case_id}: missing baseline file {bpath}", file=sys.stderr)
            failed += 1
            continue

        rc, stdout, stderr = run_binary(binary, tc.args)
        diffs: list[str] = []

        if tc.kind == "error_exit":
            if rc == 0:
                diffs.append(f"expected non-zero exit code, got 0 (stdout={stdout[:120]!r})")
            elif not (stderr.strip() or stdout.strip()):
                diffs.append(f"exited {rc} but produced no error diagnostic on stderr/stdout")
        elif rc != 0:
            diffs.append(f"non-zero exit code: {rc}; stderr={stderr.strip()!r}")
        elif tc.kind == "json":
            expected = json.loads(bpath.read_text(encoding="utf-8"))
            try:
                actual = json.loads(stdout)
            except json.JSONDecodeError as exc:
                diffs.append(f"invalid JSON stdout: {exc}")
            else:
                diffs.extend(
                    compare_language_summaries(
                        expected,
                        actual,
                        dedup_nondeterministic=tc.dedup_nondeterministic,
                        max_diffs=max_diffs,
                    )
                )
        elif tc.kind == "json2":
            expected = json.loads(bpath.read_text(encoding="utf-8"))
            try:
                actual = json.loads(stdout)
            except json.JSONDecodeError as exc:
                diffs.append(f"invalid JSON2 stdout: {exc}")
            else:
                diffs.extend(
                    compare_json2(
                        expected,
                        actual,
                        dedup_nondeterministic=tc.dedup_nondeterministic,
                        max_diffs=max_diffs,
                    )
                )
        elif tc.kind == "csv_byfile":
            expected_text = bpath.read_text(encoding="utf-8")
            actual_text = normalize_csv_byfile(stdout)
            diffs.extend(compare_text(expected_text, actual_text))
        elif tc.kind == "csv_stream":
            expected_text = bpath.read_text(encoding="utf-8")
            actual_text = normalize_csv_stream(stdout)
            diffs.extend(compare_text(expected_text, actual_text))
        elif tc.kind == "cloc_yaml":
            expected_text = bpath.read_text(encoding="utf-8")
            actual_text, errs = normalize_cloc_yaml(stdout)
            diffs.extend(errs)
            if not errs:
                diffs.extend(compare_text(expected_text, actual_text))
        elif tc.kind == "sql":
            expected_text = bpath.read_text(encoding="utf-8")
            actual_text, errs = normalize_sql(stdout)
            diffs.extend(errs)
            if not errs:
                diffs.extend(compare_text(expected_text, actual_text))
        elif tc.case_id == "cli_version":
            expected_text = bpath.read_text(encoding="utf-8")
            diffs.extend(compare_cli_version(expected_text, stdout))
        elif tc.case_id == "cli_languages_list":
            expected_text = bpath.read_text(encoding="utf-8")
            diffs.extend(compare_cli_languages_list(expected_text, stdout))
        else:
            expected_text = bpath.read_text(encoding="utf-8")
            diffs.extend(compare_text(expected_text, stdout))

        if diffs:
            failed += 1
            print(f"FAIL  {tc.case_id} ({' '.join(tc.args)})")
            for line in diffs[: max_diffs + 5]:
                print(f"      {line}")
        else:
            passed += 1
            print(f"PASS  {tc.case_id}")

    elapsed = time.monotonic() - t0
    total = passed + failed
    print(f"\nParity summary: {passed}/{total} passed, {failed} failed ({elapsed:.2f}s) for {binary}")
    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Differential E2E parity oracle & verifier for scc-blood.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--generate", action="store_true", help="Generate baselines using the scc-go oracle.")
    group.add_argument("--verify", type=Path, metavar="BINARY", help="Verify BINARY against pinned baselines.")
    group.add_argument("--list", action="store_true", help="List all test cases in the parity matrix.")
    parser.add_argument(
        "--oracle",
        type=Path,
        default=DEFAULT_ORACLE,
        help=f"Oracle binary for --generate (default: {DEFAULT_ORACLE})",
    )
    parser.add_argument(
        "--case",
        action="append",
        dest="cases",
        help="Restrict --verify to specific case_id(s) (repeatable).",
    )
    parser.add_argument(
        "--max-diffs",
        type=int,
        default=20,
        help="Maximum per-file diffs printed per failing test case (default: 20).",
    )
    args = parser.parse_args()

    if args.list:
        for tc in build_test_matrix():
            print(f"{tc.case_id:<40} [{tc.kind:<10}] {' '.join(tc.args)}")
        return 0

    if args.generate:
        return do_generate(args.oracle)

    return do_verify(args.verify, args.cases, args.max_diffs)


if __name__ == "__main__":
    raise SystemExit(main())
