# Changelog

All notable changes to `scc-blood` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project is an experimental port of [`boyter/scc`](https://github.com/boyter/scc) to Blood and uses `0.0.x` pre-release versions while Blood itself is pre-alpha.

## [0.0.4] - 2026-12-30

### Changed

- Upgraded Blood toolchain from `0.0.25` to **`0.0.28`** via `grisetio/blood-nix` (`v0.9.0`; zero Blood source changes required — `blood check`, `blood lint`, `34/34` `blood test`, and `68/68` parity pass cleanly).
- Switched `flake.nix` from hardcoded `blood-nix.legacyPackages.${system}.blood_0_0_25` to `blood-nix.packages.${system}.blood` so downstream flakes using `inputs.blood-nix.follows` stay compatible across `blood-nix` upgrades while `scc-blood`'s own `flake.lock` pins Blood `0.0.28`.
- Updated `scc-blood` version to `0.0.4` across `package.blood`, `flake.nix`, and CLI `--version` (`scc-blood 0.0.4 (scc 4.2.0 (beta) parity)`), with dynamic version checks in `src/conformance_tests.blood` and `bench/verify_parity.py`.

## [0.0.3] - 2026-12-30

*First tagged GitHub Release (`v0.0.3`).*

### Added

- Native **Blood** (`.blood`, `#!/usr/bin/env blood`) language support via a `languages_extra.json` overlay merged by `scripts/gen_languages.py` (**383** built-in languages total, leaving the pinned `ref/scc` submodule untouched and preserving 100% parity across all 382 upstream languages).
- Blood syntax definition grounded in official `anomalyco/blood-textmate` (`syntaxes/blood.tmLanguage.json`) and `anomalyco/blood` lexer rules: `//` and `///` line comments (no `/* */` block comments), raw strings (`r"..."`, `r#"..."#`, ...), block strings (`"""..."""`), character literals (`'...'`), and Blood control-flow plus `?`/`??` complexity tokens.
- Explicit `scc-blood` versioning across `package.blood`, `flake.nix`, `--version` (`scc-blood 0.0.3 (scc 4.2.0 (beta) parity)`), `CHANGELOG.md`, and Git tag `v0.0.3`.
- Unit tests covering Blood language counting edge cases and a version-sync check enforcing `SCC_BLOOD_VERSION == package.blood`.

## [0.0.2] - 2026-12-30

*Optimization and Nix packaging milestone.*

### Added

- Reproducible offline Nix package (`packages.default` providing both `scc-blood` and the `bscc` alias, built for portable `x86-64-v3` with AVX2 on `x86_64-linux`) and `apps.default`.
- `How to Install` and `How to Use` sections in `README.md`.

### Changed

- Step 4 performance optimizations: 19 AVX2 SIMD fast-path scanners (`std.bytes.find_stop_nibble`), vectorized heuristic prefilters, compact 28-byte `TrieNode` + `.rodata` packed language tables, zero-allocation hot paths (`0` `scc_blood` `LoopTrap`s), and work-stealing `PoolTasks` parallelism — achieving **2.26×–8.05×** speedup over Go `scc`, **4.9×–13.7×** lower peak RSS, and a **1.60–1.62 MiB** stripped binary.

## [0.0.1] - 2026-12-29

*Initial functional port milestone (benchmark baseline preserved in `bench/results_step3.json`).*

### Added

- Initial complete pure Blood `0.0.25` port (zero `unsafe`, zero external Blood dependencies) of the `boyter/scc` core engine and CLI with **68/68** differential parity against `ref/scc` @ `339835b9` (`scc` v4.2.0-beta).
- Deterministic edge-case corpus (`bench/corpus_edge/`), 68-case differential parity harness (`bench/verify_parity.py` + `src/conformance_tests.blood`), and comparative Go vs Blood vs Rust `tokei` benchmark suite (`bench/run_benchmarks.py`).

[0.0.4]: https://github.com/pbellon/scc-blood/releases/tag/v0.0.4
[0.0.3]: https://github.com/pbellon/scc-blood/releases/tag/v0.0.3
