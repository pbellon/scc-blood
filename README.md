# scc-blood

An experimental port of [`boyter/scc`](https://github.com/boyter/scc) to [Blood](https://github.com/anomalyco/blood) (`v0.0.4`, built with Blood `0.0.28` — see [CHANGELOG.md](CHANGELOG.md)).

Please note this is not a replacement for `scc`, but an experiment to measure what it costs to port a mature Go project like `scc` to the new Blood language, and how the result compares in performance, memory usage, and code size. Blood is still pre-alpha with no stability guarantees before 1.0, so use this with caution; for a production line counter, use [`boyter/scc`](https://github.com/boyter/scc) directly.

A few `scc` v4 features are intentionally not ported: git `history` reports (`--hotspots`, `--coupling`, `--by-author`, `--timeline`), the `--mcp` server, and `--report` standalone HTML infographics. On the flip side, `scc-blood` adds native support for `.blood` files on top of the 382 upstream languages.

## Why `scc` & Parity

`scc` is a good test case for this experiment: it mixes I/O-heavy directory traversal (`.gitignore` / `.ignore` rules), a 382-language lexer, code metrics (complexity, COCOMO, LOCOMO, ULOC, BLAKE2b deduplication), and ships enough fixtures to verify behavior automatically.

Everything is tested against the pinned Go reference (`ref/scc` @ `339835b9`, `scc` v4.2.0-beta) for 100% behavioral parity:

- **68/68** differential CLI/formatter baselines passing (parallel and `--jobs 1`), with all 382 upstream languages matching `scc` byte-for-byte.
- **0-diff** against Go `scc` on a 6,000-file synthetic corpus (`74 MiB`, `2.75M` lines) across default, `--no-complexity`, `--uloc --dryness`, and `-d` modes.
- Pure Blood (`0 unsafe`, `0` external Blood dependencies), `0` `blood lint` findings, and `34/34` `blood test` passing.

## Benchmarks

Measured on a Ryzen 7 Pro 7735U (8 cores / 16 threads, Linux, warm cache) using `hyperfine` and GNU `time`, comparing Go `scc` (Go 1.27.4), `scc-blood` (compiled with Blood `0.0.25`, `--release --opt 3 --lto full`), and Rust `tokei 15.0.0`.

Three test corpora are used:

- **Small real repo**: `ref/scc` itself (224 files, 15 languages).
- **Many-language repo**: `ref/scc/examples` (273 files across 186 languages — stresses startup and language loading).
- **Large repo**: a generated 6,000-file corpus (74 MiB, 2.75M lines — stresses raw throughput and memory).

### Speed

| Benchmark | Go `scc` | `scc-blood` | Rust `tokei` |
|---|---:|---:|---:|
| Small real repo (224 files) | 18.5 ms | **6.7 ms** (2.8× faster) | 34.9 ms |
| Many-language repo (186 languages) | 83.2 ms | **12.2 ms** (6.8× faster) | 31.3 ms |
| Large repo (6,000 files, 74 MiB) | 104.7 ms | **46.3 ms** (2.3× faster) | 235.4 ms |
| Large repo, single-threaded | 285.4 ms | **187.2 ms** (1.5× faster) | — |
| Large repo, `--no-complexity --no-cocomo` | 75.4 ms | **31.3 ms** (2.4× faster) | 233.2 ms |
| Large repo, `--uloc --dryness` | 946.7 ms | **117.6 ms** (8.1× faster) | — |
| Large repo, `--no-duplicates` (`-d`) | 162.4 ms | **65.9 ms** (2.5× faster) | — |

### Memory, Binary Size & Code Size

| Metric | Go `scc` | `scc-blood` | Rust `tokei` |
|---|---:|---:|---:|
| Peak RAM — small repo | 24.0 MiB | **4.9 MiB** (4.9× less) | 11.6 MiB |
| Peak RAM — many-language repo | 97.6 MiB | **7.1 MiB** (13.7× less) | 9.0 MiB |
| Peak RAM — large repo | 48.3 MiB | **5.5 MiB** (8.8× less) | 12.1 MiB |
| Peak RAM — large repo (`--uloc --dryness`) | 329.5 MiB | **47.4 MiB** (7.0× less) | — |
| Stripped binary size | 17.0 MiB | **1.6 MiB** (10.5× smaller) | 4.6 MiB |
| Production code (excl. language DB) | 19,636 LOC | **17,949 LOC** | — |

The first unoptimized Blood port was already much lighter on RAM than Go, though slightly slower on the 6,000-file repo (`115.8 ms` vs `104.7 ms`). Adding SIMD fast scanners and removing hot-path allocations brought it to `46.3 ms` (**2.3× faster than Go**). Full tables, before/after numbers, CPU instruction counts, and allocation profiles are in [bench/results.md](bench/results.md) (recorded on Blood `0.0.25`; not yet re-run on `0.0.28`).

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

`scc-blood` and its `bscc` alias are CLI-compatible with `boyter/scc` across core flags and formatters, and add `-j` / `--jobs N` to control parallel worker threads (`0` = auto).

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
├── CHANGELOG.md           # Release history
├── flake.nix              # Nix package (scc-blood + bscc), app, and devShell
├── languages_extra.json   # Built-in Blood (.blood) language overlay
├── package.blood          # Blood package manifest (std only, zero external deps)
├── src/                   # Pure Blood implementation, unit/property/conformance tests & micro-benches
├── scripts/               # Deterministic codegen (ref/scc/languages.json + languages_extra.json -> src/languages_data.blood)
├── bench/                 # 68-case parity oracle/baselines, corpus generators, benchmark harness & results
└── ref/scc/               # Pinned upstream boyter/scc git submodule (v4.2.0-beta @ 339835b9)
```

## Credits

- All language definitions, counting semantics, metrics, and reference fixtures originate from Ben Boyter and contributors' [`boyter/scc`](https://github.com/boyter/scc) (MIT License).
- Built with the [Blood](https://github.com/anomalyco/blood) `0.0.28` toolchain packaged via [`grisetio/blood-nix`](https://github.com/grisetio/blood-nix).
