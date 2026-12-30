# scc-blood

An experimental port of the core counting engine and CLI of [`boyter/scc`](https://github.com/boyter/scc) to pure **Blood `0.0.28`** (`zero unsafe`, zero external Blood dependencies). Current release: **`v0.0.4`** (see [CHANGELOG.md](CHANGELOG.md)).

> **Note — Experiment, Not a Replacement**
>
> This repository is an engineering experiment, **not** an attempt to replace `boyter/scc`. Blood `0.0.28` is pre-alpha with no API or language stability guarantees prior to 1.0, and several `scc` v4 features (`history` / `go-git`, the `mcp` server, and `--report` standalone HTML infographics) are intentionally out of scope. If you want a production line counter, use [`boyter/scc`](https://github.com/boyter/scc) directly.

## Why `scc` & Project Goal

The goal of this experiment is to measure the real-world impact—wall-clock time, peak memory, hardware PMU efficiency, binary size, ergonomics, and code size—of porting a non-trivial I/O- and compute-heavy systems CLI to Blood under a **strict 100% bug-for-bug behavioral parity contract** against the Go reference implementation (pinned as a git submodule at `ref/scc` @ `339835b9`, `scc` v4.2.0-beta).

`scc` is a strong benchmark target for this kind of evaluation:

- Self-contained byte-level finite-state machine + Trie lexer across **382 languages** defined in `languages.json`.
- Real multi-file directory walking with nested `.gitignore`, `.ignore`, `.sccignore`, `.gitmodules`, and `.git/info/exclude` semantics.
- Rich code metrics: cyclomatic complexity, `--cognitive` nesting-weighted complexity, COCOMO, LOCOMO, ULOC, DRYness, and BLAKE2b-256 duplicate elimination (`-d`).
- Extensive upstream fixtures (`ref/scc/examples/`, `*_test.go`) enabling automated field-by-field differential verification against the Go binary.

## Scope & Parity Contract

### Included

- **Language database**: **383** built-in languages — all 382 upstream `ref/scc/languages.json` definitions plus native **Blood** (`.blood`, `#!/usr/bin/env blood`) via `languages_extra.json` — packed into `.rodata` by `scripts/gen_languages.py` (`src/languages_data.blood`), plus runtime `--languages-file` JSON loading and overrides.
- **Detection & disambiguation**: Filename, compound-extension, and shebang (`#!` / `env`) detection; all 12 heuristic regex/literal disambiguators (e.g. `.h`, `.m`, `.v`); `--count-as`, `--count-as-pattern`, `--remap-unknown`, and `--remap-all`.
- **Counting engine**: Exact 9-state generic FSM + compact 28-byte `Trie` + **19 AVX2 SIMD specialized fast scanners** (`src/counter_fast.blood`, `src/counter_fast_ext.blood`), COBOL/RPG/IBM i column rules, UTF-8/UTF-16 BOM decoding, binary/minified/generated detection.
- **Parallel walker & ignores**: Fused work-stealing parallel walk+count (`PoolTasks`, controllable via `-j`/`--jobs`), `.gitignore`/`.ignore`/`.sccignore`/`.gitmodules`/`.git/info/exclude`, `--exclude-dir`, `--include-ext`, `--exclude-ext`, `--not-match`, symlinks.
- **Metrics & formatters**: Cyclomatic complexity, `--cognitive`, COCOMO, LOCOMO, ULOC, DRYness, BLAKE2b-256 deduplication (`-d`), all 12 standard formatters (`tabular`, `wide`, `json`, `json2`, `csv`, `csv-stream`, `cloc-yaml`, `html`, `html-table`, `sql`, `sql-insert`, `openmetrics`), `--format-multi`, `@flags.txt`, `.sccconfig` discovery with write-flag isolation, and Levenshtein flag suggestions.

### Out of Scope

- `scc` v4 git history reports (`--hotspots`, `--coupling`, `--by-author`, `--timeline` / `go-git`).
- `--mcp` Model Context Protocol server.
- `--report` standalone HTML infographic generator.

### Verified Parity

- **68/68** pinned Go-oracle differential baselines (`bench/verify_parity.py`) passing in both parallel (`PoolTasks`) and single-threaded (`--jobs 1`) modes for both `native` and `generic` release builds. All **382 upstream languages** remain 100% byte-for-byte faithful to `ref/scc` @ `339835b9`, with only two intentional `scc-blood` additions: `--version` reports `scc-blood 0.0.4 (scc 4.2.0 (beta) parity)` and `--languages` includes `Blood (blood)`.
- **0-diff** exact JSON and tabular parity against `scc-go` on a deterministic 6,000-file synthetic multi-language corpus (`large_6k`, 74.07 MiB, 2,752,107 lines, 13 `scc` languages) across `default`, `--no-complexity --no-cocomo`, `--uloc --dryness`, and `--no-duplicates`.
- Full `blood test` suite passing (including in-process 68/68 Go-oracle conformance in `src/conformance_tests.blood`, native Blood counting & version-sync unit tests, `std.sys.MemFs` walker tests, and 256 `std.Tape` property-test cases asserting 19-language fast-vs-generic equivalence), with **0 `unsafe`** occurrences, **0 `blood lint` findings**, and **0 `scc_blood` `LoopTrap`s**.

## Measured Results Summary

Full tables, hardware counters, micro-benchmarks, and allocation profiles are in [bench/results.md](bench/results.md) and [bench/results.json](bench/results.json) (Step 3 initial-port baseline preserved in [bench/results_step3.json](bench/results_step3.json)).

**Conditions**: AMD Ryzen 7 Pro 7735U (8 cores / 16 threads, x86_64 AVX2, 30.12 GiB RAM), Linux 6.18.67, warm page cache, sequential `hyperfine -N` (2.0.0 with hardware PMU counters) and GNU `time -v` (median of 3). Comparators: `go1.27.4` (`scc` v4.2.0-beta), `blood 0.0.25` (`--release --opt 3 --lto full`, `BLOOD_CPU=native`), and Rust `tokei 15.0.0`. Note: the recorded benchmark tables in `bench/results.md` / `bench/results.json` were measured on Blood `0.0.25` (full `hyperfine`/PMU runs have not been re-executed on Blood `0.0.28`).

### Wall-Clock Performance (`hyperfine -N`)

| Workload | Go `scc` | Blood Step 3 (Initial Port) | Blood Step 4 (Optimized) | Step 4 vs Go | Rust `tokei 15.0.0` |
|---|---:|---:|---:|---:|---:|
| **W1** `ref/scc` (224 files, 15 langs) | 18.46 ms | 9.44 ms | **6.67 ms** (`-j 4`: **6.17 ms**) | **2.77×** (**2.99×**) | 34.88 ms |
| **W2** `ref/scc/examples` (273 files, 186 langs) | 83.24 ms | 22.82 ms | **12.23 ms** | **6.81×** | 31.34 ms |
| **W3** `large_6k` all-core (6,000 files, 74 MiB) | 104.71 ms | 115.80 ms | **46.29 ms** (1,600 MiB/s) | **2.26×** | 235.37 ms |
| **W3** `large_6k` 4-thread (`4t` vs `-j 4`) | 110.84 ms | 148.02 ms | **68.45 ms** (1,082 MiB/s) | **1.62×** | — |
| **W3** `large_6k` 1-thread (`1t` vs `--jobs 1`) | 285.42 ms | 350.72 ms | **187.18 ms** (396 MiB/s) | **1.52×** | — |
| **W3** `--no-complexity --no-cocomo` | 75.41 ms | 90.90 ms | **31.25 ms** (2,370 MiB/s) | **2.41×** | 233.20 ms |
| **W3** `--uloc --dryness` | 946.73 ms | 176.24 ms | **117.63 ms** (630 MiB/s) | **8.05×** | — |
| **W3** `--no-duplicates` (`-d`, BLAKE2b-256) | 162.42 ms | 137.38 ms | **65.92 ms** (1,124 MiB/s) | **2.46×** | — |

### Memory, CPU Efficiency, Binary Size & Code Size

| Metric | Go `scc` | Blood Step 3 | Blood Step 4 | Rust `tokei 15.0.0` |
|---|---:|---:|---:|---:|
| **Peak RSS — W1** (`ref/scc`) | 24.03 MiB | 5.30 MiB | **4.86 MiB** (4.9× less than Go) | 11.59 MiB |
| **Peak RSS — W2** (`examples`, 186 langs) | 97.59 MiB | 22.55 MiB | **7.11 MiB** (13.7× less than Go) | 8.96 MiB |
| **Peak RSS — W3** (`large_6k`, all-core / 1T) | 48.34 / 29.09 MiB | 6.17 / 5.92 MiB | **5.49 / 3.62 MiB** (8.8× / 8.0× less) | 12.08 MiB |
| **Peak RSS — W3** `--uloc --dryness` | 329.46 MiB | 46.30 MiB | **47.36 MiB** (7.0× less than Go) | — |
| **Peak RSS — W3** `--no-duplicates` (`-d`) | 40.99 MiB | 6.17 MiB | **7.24 MiB** (5.7× less than Go) | — |
| **W3 PMU Instructions** (`hyperfine 2.0.0`) | 1,655M | 4,556M | **889M** (46% fewer than Go) | 6,716M |
| **W3 Heap Allocs** (`blood profile --alloc`) | — | 153.4K (13.4 MiB) | **19.4K (4.7 MiB)**, **0 `LoopTrap`s** | — |
| **Stripped Binary Size** (raw) | 16.98 MiB (24.48) | 1.47 MiB (1.47) | **1.62 MiB** (1.62; 9,694 `ymm`) | 4.58 MiB (5.96) |
| **Prod LOC** (excl. language DB & external deps) | 19,636 LOC | 12,249 LOC | **17,949 LOC** (0 external deps, 0 `unsafe`) | — |

Key optimization takeaways from Step 3 → Step 4:

- **Pass 4A** (zero-allocation counter/walker hot paths, `@overflow(wrap)` removing all 31 `code_state` `LoopTrap`s, 28-byte compact `TrieNode`, fused work-stealing walk+count, sharded BLAKE2b deduplication) cut W2 RSS by **3.2×** (`22.55 → 7.11 MiB`) and W3 heap allocations by **6.5×**.
- **Pass 4B** (19 AVX2 SIMD nibble-LUT fast scanners + vectorized heuristic prefilters skipping `Trie` construction on fast-path languages) reduced W3 CPU instructions **5.13×** (`4,556M → 889M`) and flipped W3 wall time from `0.50×` Go (`115.80 ms`) to **2.26× faster than Go** (`46.29 ms`).

## How to Install

### Try directly via Nix (no install)

```sh
# Latest main
nix run github:pbellon/scc-blood -- .

# Pinned v0.0.4 release tag
nix run github:pbellon/scc-blood/v0.0.4 -- .
```

### Install into your user profile via Nix

Installs both `scc-blood` and the shorter `bscc` alias (built offline for portable `x86-64-v3` with AVX2 on `x86_64-linux`, or native `aarch64-linux`):

```sh
nix profile install github:pbellon/scc-blood/v0.0.4
# Or track main:
nix profile install github:pbellon/scc-blood
```

### NixOS / Home Manager flake input

Add `scc-blood` to your `flake.nix` inputs (pinning `v0.0.4` or tracking `main`):

```nix
inputs = {
  nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  scc-blood = {
    url = "github:pbellon/scc-blood/v0.0.4";
    inputs.nixpkgs.follows = "nixpkgs";
  };
};
```

Then include the package in `home.packages` (or `environment.systemPackages`):

```nix
home.packages = [
  inputs.scc-blood.packages.${pkgs.stdenv.hostPlatform.system}.default
];
```

### From source (without Nix)

Nix is **not** required to build or use `scc-blood` — only the Blood toolchain (`0.0.28`, available on Linux x86-64/arm64, macOS Apple Silicon, and experimental Windows) is needed. Follow the [official Blood installation instructions](https://github.com/anomalyco/blood#get-started), then build directly without cloning submodules (`src/languages_data.blood` is checked in):

```sh
git clone --branch v0.0.4 --depth 1 https://github.com/pbellon/scc-blood.git
cd scc-blood
blood build --release --opt 3 --lto full -o scc-blood
install -Dm755 scc-blood ~/.local/bin/scc-blood
ln -sf scc-blood ~/.local/bin/bscc
```

To run the full upstream Go parity suite and comparative benchmarks (`--recurse-submodules` + `nix develop`), see [Reproducing Locally](#reproducing-locally).

## How to Use

`scc-blood` and its `bscc` alias are CLI-compatible with `boyter/scc` across core flags and formatters (excluding v4 `history`, `--mcp`, and `--report`), and add `-j` / `--jobs N` to control parallel worker threads (`0` = auto).

```sh
# Default repository summary (current directory or explicit paths)
bscc
bscc path/to/repo

# Wide table with complexity density (Complexity/Lines)
bscc -w

# Per-file breakdown sorted by lines of code
bscc --by-file --sort code

# Unique lines of code (ULOC) + DRYness, and exact duplicate elimination (-d)
bscc --uloc --dryness
bscc -d

# Nesting-weighted cognitive complexity and LOCOMO LLM regeneration estimate
bscc --cognitive
bscc --locomo

# Machine-readable and HTML outputs
bscc --format json
bscc --format csv
bscc --format html -o report.html

# Filtering, custom extension mapping, and full language list (383 languages, incl. Blood)
bscc --exclude-dir vendor,dist --include-ext rs,go,blood
bscc --count-as jsp:html
bscc --languages

# Control worker concurrency (default: all hardware threads)
bscc -j 4
bscc --jobs 1
```

## Reproducing Locally

### Prerequisites

Clone with the `ref/scc` submodule and enter the pinned Nix development shell (provides Go 1.27.4, Blood 0.0.28 via `blood-nix`, `tokei 15.0.0`, `hyperfine 2.0.0`, GNU `time 1.10`, and `python3`):

```sh
git clone --recurse-submodules https://github.com/pbellon/scc-blood.git
cd scc-blood
nix develop
```

### Build

Inside `nix develop`, Nix's `cc-wrapper` sets `NIX_ENFORCE_NO_NATIVE=1` by default, which strips `-march=native`. Pass `NIX_ENFORCE_NO_NATIVE=0` for native AVX2 builds:

```sh
# Native CPU build (AVX2 / host ISA)
NIX_ENFORCE_NO_NATIVE=0 BLOOD_CPU=native blood build --release --opt 3 --lto full -o scc-blood

# Portable generic x86_64/aarch64 build
BLOOD_CPU=generic blood build --release --opt 3 --lto full -o scc-blood-generic
```

### Test, Lint & Parity Verification

```sh
# Static checks and unit / MemFs / property / in-process conformance tests
blood check
blood lint
blood test
blood test --release --skip-tag prop

# Verify generated language table matches ref/scc/languages.json + languages_extra.json
python3 scripts/gen_languages.py --check

# Run the 68-case differential parity verifier against pinned Go baselines
python3 bench/verify_parity.py --verify ./scc-blood
```

### Run the Full Comparative Benchmark Suite

`bench/run_benchmarks.py` rebuilds `scc-go`, `scc-blood-generic`, and `scc-blood-native` into `bench/bin/`, enforces all 68-case and 6,000-file parity gates, runs all `hyperfine -N`, GNU `time -v`, `blood bench`, and `blood profile --alloc` workloads sequentially, cleans up `/tmp/scc-blood-large-6k`, and regenerates `bench/results.md` and `bench/results.json`:

```sh
python3 bench/run_benchmarks.py
```

## Repository Layout

```text
scc-blood/
├── CHANGELOG.md               # Release history (Keep a Changelog)
├── flake.nix                  # Reproducible package (`scc-blood` + `bscc`), app, and devShell
├── languages_extra.json       # Additional built-in language overlay (Blood `.blood`)
├── package.blood              # Blood 0.0.28 package manifest (std-store only, zero external deps)
├── src/
│   ├── main.blood             # CLI entrypoint wiring Env / Fs / Stdio / Clock / PoolTasks
│   ├── lib.blood              # Pipeline orchestration, fused parallel walk+count, sharded dedup
│   ├── cli.blood              # Flag parser, @flags.txt, .sccconfig isolation, Levenshtein suggestions
│   ├── types.blood            # Core structs, enums, defaults, version constants
│   ├── languages_data.blood   # Generated packed .rodata table for all 383 languages (382 upstream + Blood)
│   ├── languages_loader.blood # Registry + runtime --languages-file JSON loader & claim resolver
│   ├── trie.blood             # Compact 28-byte TrieNode & LanguageFeature builder
│   ├── detector.blood         # Extension / filename / shebang / 12 heuristic disambiguators
│   ├── regex.blood            # Pure-Blood regex engine with AVX2 literal prefilters
│   ├── counter.blood          # Generic 9-state FSM, ULOC, cognitive complexity, minified/generated
│   ├── counter_fast.blood     # AVX2 SIMD fast scanners (C-family, Go, Rust, JS, TS, Java, C#, CSS)
│   ├── counter_fast_ext.blood # AVX2 SIMD fast scanners (Python, HTML, Shell/BASH/Zsh, JSON/Markdown)
│   ├── counter_special.blood  # COBOL, RPG, IBM i column rules & specialized divergences
│   ├── encoding.blood         # UTF-8 / UTF-16 BE/LE BOM decoder
│   ├── blake2b.blood          # Pure-Blood RFC 7693 BLAKE2b-256
│   ├── gitignore.blood        # .gitignore / .ignore / .sccignore / .gitmodules matcher
│   ├── walker.blood           # Directory walker & exclusion filters
│   ├── metrics.blood          # COCOMO, LOCOMO, DRYness, Size units, summary aggregation & sorting
│   ├── formatters_tabular.blood # Tabular & wide formatters (locale commas, UAX29/East-Asian width)
│   ├── formatters_extra.blood # JSON, JSON2, CSV, CSV-stream, cloc-yaml, HTML, SQL, OpenMetrics
│   ├── scc_tests.blood        # Unit, MemFs, fast-vs-generic differential & std.Tape property tests
│   ├── conformance_tests.blood# In-process 68/68 Go-oracle conformance test suite
│   └── scc_bench.blood        # 10 native micro-benchmarks (`blood bench`)
├── scripts/
│   └── gen_languages.py       # Deterministic ref/scc/languages.json + languages_extra.json -> src/languages_data.blood codegen
├── bench/
│   ├── verify_parity.py       # 68-case differential E2E parity oracle & verifier
│   ├── gen_edge_corpus.py     # Deterministic 56-file edge-case corpus generator
│   ├── corpus_edge/           # Generated edge-case fixtures
│   ├── custom_languages.json  # Fixture for --languages-file parity test
│   ├── baselines/             # 68 pinned scc-go baseline outputs + manifest.json
│   ├── gen_large_corpus.py    # Deterministic 6,000-file (~74 MiB) synthetic corpus generator
│   ├── run_benchmarks.py      # End-to-end sequential Go vs Blood vs Tokei benchmark harness
│   ├── results.md             # Full comparative benchmark report (incl. Step 3 vs Step 4 deltas)
│   ├── results.json           # Machine-readable Step 4 benchmark data
│   └── results_step3.json     # Preserved Step 3 initial-port benchmark baseline
└── ref/
    └── scc/                   # Pinned upstream boyter/scc git submodule (v4.2.0-beta @ 339835b9)
```

## Credits

- All language definitions, counting semantics, metrics, and reference fixtures originate from Ben Boyter and contributors' [`boyter/scc`](https://github.com/boyter/scc) (MIT License).
- Built with the [Blood](https://github.com/anomalyco/blood) `0.0.28` toolchain packaged via [`grisetio/blood-nix`](https://github.com/grisetio/blood-nix).
