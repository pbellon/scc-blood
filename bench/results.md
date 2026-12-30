# Comparative Benchmark Results: Go `scc` vs Blood `scc-blood` vs Rust `tokei`

> Generated sequentially inside `nix develop` with zero CPU contention, warm page cache, `hyperfine -N`, GNU `time -v` (median of 3), `blood bench --samples 10`, and `blood profile --alloc`.

## 1. Environment & Toolchain

| Property | Value |
|---|---|
| CPU | `AMD Ryzen 7 Pro 7735U with Radeon Graphics` (8 cores / 16 threads, `x86_64`) |
| ISA Flags | `sse4_1, sse4_2, avx, avx2, fma, bmi1, bmi2, popcnt, aes, vaes, sha_ni` |
| RAM | `30.12 GiB` |
| OS / Kernel | `Linux 6.18.67 x86_64 GNU/Linux` (`perf_event_paranoid=2`) |
| Go | `go version go1.27.4 linux/amd64` (`scc version 4.2.0 (beta)`) |
| Blood | `blood 0.0.25 (store vintage #e480e909)` (`scc version 4.2.0 (beta)`) |
| Rust Reference | `tokei 15.0.0 compiled with serialization support: json, cbor, yaml` |
| Harness Tools | `hyperfine 2.0.0`, `time (GNU Time) 1.10`, `Python 3.14.10` |
| Large Synthetic Corpus (`W3`) | `6,000` countable files (`74.07 MiB`, `190` exact duplicates) + `120` ignored files, seed `20260412`, manifest `6a25a7d700b9ab52` |

## 2. Mandatory Parity Gate

| Check | Result | Details |
|---|---|---|
| `bench/bin/scc-blood-generic` (68 baselines) | **PASS** | `68/68 passed` |
| `bench/bin/scc-blood-native` parallel (68 baselines) | **PASS** | `68/68 passed` |
| `bench/bin/scc-blood-native --jobs 1` (68 baselines) | **PASS** | `68/68 passed` |
| `large_6k` default (`scc-go` vs `scc-blood-native`) | **0-diff PASS** | 13 langs, 6,000 files, 2,752,107 lines, 2,413,638 code, 905,294 cx, 77,666,795 B |
| `large_6k --no-complexity --no-cocomo` (`scc-go` vs `scc-blood-native`) | **0-diff PASS** | 13 langs, 6,000 files, 2,752,107 lines, 2,413,638 code, 0 cx, 77,666,795 B |
| `large_6k --uloc --dryness` (`scc-go` vs `scc-blood-native`) | **0-diff PASS** | 13 langs, 6,000 files, 2,752,107 lines, 2,413,638 code, 905,294 cx, 77,666,795 B |
| `large_6k --no-duplicates` (`scc-go` vs `scc-blood-native`) | **0-diff PASS** | 13 langs, 5,815 files, 2,666,748 lines, 2,366,017 code, 741,116 cx, 75,124,176 B |

## 2b. Step 3 (Initial Port) vs Step 4 (Optimized: Pass 4A + Pass 4B)

> Baseline Step 3 numbers pinned in `bench/results_step3.json`; Step 4 incorporates Pass 4A (zero-alloc counter/walker, 0 `LoopTrap`s, 28B compact Trie, fused work-stealing walk+count, sharded BLAKE2b dedup) and Pass 4B (19 AVX2 SIMD fast language scanners + vectorized heuristics).

### Wall-Clock Speedup Delta (`scc-blood-native`)

| Workload | Step 3 Blood (ms) | Step 3 vs `scc-go` | Step 4 Blood (ms) | Step 4 vs `scc-go` | Step 4 / Step 3 |
|---|---:|---:|---:|---:|---:|
| W1 `ref/scc` default | 9.44 | 1.63× | **6.67** | **2.77×** | **1.41×** |
| W1 `ref/scc` (`-j 4`) | 8.43 | 1.83× | **6.17** | **2.99×** | **1.37×** |
| W1 `ref/scc` (`--jobs 1`) | 16.01 | 0.96× | **10.46** | **1.76×** | **1.53×** |
| W1 `--no-complexity --no-cocomo` | 7.03 | 2.27× | **7.22** | **2.44×** | **0.97×** |
| W1 `--by-file --format json` | 8.64 | 1.85× | **7.23** | **2.94×** | **1.19×** |
| W2 `ref/scc/examples` (186 langs) | 22.82 | 3.05× | **12.23** | **6.81×** | **1.87×** |
| W3 `large_6k` default (all-core) | 115.80 | 0.50× | **46.29** | **2.26×** | **2.50×** |
| W3 `large_6k` (`-j 4`) | 148.02 | 0.39× | **68.45** | **1.53×** | **2.16×** |
| W3 `large_6k` (`--jobs 1`) | 350.72 | 0.17× | **187.18** | **0.56×** | **1.87×** |
| W3 `--no-complexity --no-cocomo` | 90.90 | 0.55× | **31.25** | **2.41×** | **2.91×** |
| W3 `--uloc --dryness` | 176.24 | 3.86× | **117.63** | **8.05×** | **1.50×** |
| W3 `--no-duplicates` (`-d`) | 137.38 | 0.82× | **65.92** | **2.46×** | **2.08×** |

### Peak RAM Delta (GNU `time -v` Max RSS)

| Workload | Step 3 Blood (MiB) | Step 4 Blood (MiB) | Step 3 → 4 Reduction | Step 4 `scc-go` (MiB) | Blood vs Go RAM |
|---|---:|---:|---:|---:|---:|
| W1 `ref/scc` default | 5.30 | **4.86** | 1.09× | 24.03 | **4.9× less** |
| W2 `ref/scc/examples` (186 langs) | 22.55 | **7.11** | 3.17× | 97.59 | **13.7× less** |
| W3 `large_6k` default | 6.17 | **5.49** | 1.12× | 48.34 | **8.8× less** |
| W3 `large_6k` (`--jobs 1` vs Go `1t`) | 5.92 | **3.62** | 1.64× | 29.09 | **8.0× less** |
| W3 `large_6k --uloc --dryness` | 46.30 | **47.36** | 0.98× | 329.46 | **7.0× less** |
| W3 `large_6k --no-duplicates` | 6.17 | **7.24** | 0.85× | 40.99 | **5.7× less** |

### CPU PMU Instructions & Cycles Delta (`hyperfine 2.0.0`)

| Workload | Step 3 Insns | Step 4 Insns | Insns Reduction | Step 4 `scc-go` Insns | Step 3 → 4 Cycles | Step 3 → 4 IPC |
|---|---:|---:|---:|---:|---:|---:|
| W1 `ref/scc` default | 112.9M | **28.0M** | **4.04× fewer** | 85.0M | 43.1M → 17.4M | 2.62 → **1.61** |
| W2 `ref/scc/examples` | 149.5M | **79.2M** | **1.89× fewer** | 165.8M | 51.3M → 34.6M | 2.91 → **2.29** |
| W3 `large_6k` default | 4556.2M | **888.9M** | **5.13× fewer** | 1654.9M | 1958.1M → 426.6M | 2.33 → **2.08** |
| W3 `large_6k` (`--jobs 1` vs Go `1t`) | 4548.2M | **877.8M** | **5.18× fewer** | 1638.0M | 1030.9M → 278.7M | 4.41 → **3.15** |

### Heap Allocations & Static `LoopTrap`s Delta (`blood profile --alloc`)

| Workload | Step 3 Allocs / Bytes / Copies | Step 4 Allocs / Bytes / Copies | `scc_blood` `LoopTrap`s |
|---|---:|---:|---:|
| W1 `ref/scc` | 4.7K / 3.9MiB / 497 | **2.3K / 2.1MiB / 21** | 31 → **0** |
| W2 `ref/scc/examples` | 20.7K / 44.4MiB / 10.4K | **9.0K / 5.8MiB / 406** | 31 → **0** |
| W3 `large_6k` | 153.4K / 13.4MiB / 12.1K | **19.4K / 4.7MiB / 725** | 31 → **0** |

### Binary Size & AVX2 SIMD Delta

| Binary | Step 3 Size (`ymm`) | Step 4 Size (`ymm`) |
|---|---:|---:|
| `scc-blood-generic` | 1.468 MiB (0 `ymm`) | **1.692 MiB** (**0 `ymm`**) |
| `scc-blood-native` | 1.469 MiB (7,687 `ymm`) | **1.619 MiB** (**9,694 `ymm`**) |

### W3 (`large_6k`) Apples-to-Apples Thread Scaling: Go `scc` vs Blood `scc-blood-native`

| Concurrency | `scc-go` Wall (MiB/s) | `scc-blood-native` Wall (MiB/s) | Blood vs Go Speedup | `scc-go` RSS | Blood RSS |
|---|---:|---:|---:|---:|---:|
| 1 thread (`GOMAXPROCS=1` vs `--jobs 1`) | 285.42 ms (260) | **187.18 ms (396)** | **1.52×** | 29.09 MiB | **3.62 MiB** |
| 4 threads (`GOMAXPROCS=4` vs `-j 4`) | 110.84 ms (668) | **68.45 ms (1082)** | **1.62×** | 33.34 MiB | **3.88 MiB** |
| All cores (default parallel) | 104.71 ms (707) | **46.29 ms (1600)** | **2.26×** | 48.34 MiB | **5.49 MiB** |

## 3. Wall-Clock Benchmarks (`hyperfine -N`, warm cache)

### W1 — `ref/scc` (224 files, 15 languages, real Go/JSON repo)

#### W1a: Default `tabular`

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|
| `scc-go` | 18.46 | 1.74 | 15.83 | 25.59 | **1.00×** |
| `scc-go (1t)` | 27.98 | 2.13 | 25.07 | 38.89 | **0.66×** |
| `scc-blood-native` | 6.67 | 0.84 | 5.46 | 11.09 | **2.77×** |
| `scc-blood-native (-j 4)` | 6.17 | 0.64 | 5.08 | 8.61 | **2.99×** |
| `scc-blood-native (--jobs 1)` | 10.46 | 0.82 | 8.86 | 13.24 | **1.76×** |
| `scc-blood-generic` | 8.12 | 1.08 | 5.65 | 12.54 | **2.27×** |
| `tokei` | 34.88 | 1.53 | 32.81 | 42.37 | **0.53×** |

#### W1b: Apples-to-apples `--no-complexity --no-cocomo` vs `tokei`

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|
| `scc-go` | 17.60 | 1.55 | 15.35 | 22.42 | **1.00×** |
| `scc-blood-native` | 7.22 | 1.03 | 5.29 | 11.41 | **2.44×** |
| `tokei` | 42.14 | 3.51 | 35.17 | 49.86 | **0.42×** |

#### W1c: `--by-file --format json`

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|
| `scc-go` | 21.24 | 1.59 | 18.16 | 26.00 | **1.00×** |
| `scc-blood-native` | 7.23 | 0.88 | 5.54 | 14.63 | **2.94×** |
| `scc-blood-native (--jobs 1)` | 10.75 | 1.34 | 8.31 | 15.69 | **1.98×** |

### W2 — `ref/scc/examples` (273 files, 186 languages — lazy Trie compilation stress)

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|
| `scc-go` | 83.24 | 2.52 | 78.87 | 89.77 | **1.00×** |
| `scc-go (1t)` | 109.43 | 8.67 | 95.54 | 132.95 | **0.76×** |
| `scc-blood-native` | 12.23 | 0.59 | 11.00 | 14.52 | **6.81×** |
| `scc-blood-native (-j 4)` | 12.63 | 1.58 | 10.79 | 18.75 | **6.59×** |
| `scc-blood-native (--jobs 1)` | 19.83 | 1.88 | 16.09 | 25.72 | **4.20×** |
| `scc-blood-generic` | 12.90 | 0.74 | 11.76 | 16.06 | **6.45×** |
| `tokei` | 31.34 | 2.66 | 27.28 | 39.58 | **2.66×** |

### W3 — `large_6k` (6,000 files, 74.07 MiB, 13 languages)

#### W3a: Default `tabular` (including thread scaling)

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Throughput (MiB/s) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 104.71 | 11.15 | 84.19 | 128.76 | 707.4 | **1.00×** |
| `scc-go (4t)` | 110.84 | 11.15 | 96.79 | 132.73 | 668.2 | **0.94×** |
| `scc-go (1t)` | 285.42 | 36.04 | 245.74 | 349.68 | 259.5 | **0.37×** |
| `scc-blood-native` | 46.29 | 2.65 | 42.20 | 52.45 | 1600.3 | **2.26×** |
| `scc-blood-native (-j 4)` | 68.45 | 5.75 | 58.47 | 80.32 | 1082.0 | **1.53×** |
| `scc-blood-native (--jobs 1)` | 187.18 | 16.58 | 162.73 | 225.25 | 395.7 | **0.56×** |
| `scc-blood-generic` | 77.96 | 3.49 | 70.02 | 87.80 | 950.1 | **1.34×** |
| `tokei` | 235.37 | 19.47 | 219.65 | 293.15 | 314.7 | **0.44×** |

#### W3b: Apples-to-apples `--no-complexity --no-cocomo` vs `tokei`

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Throughput (MiB/s) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 75.41 | 6.55 | 63.97 | 87.22 | 982.3 | **1.00×** |
| `scc-blood-native` | 31.25 | 1.69 | 25.74 | 36.22 | 2370.0 | **2.41×** |
| `tokei` | 233.20 | 14.53 | 215.89 | 256.87 | 317.6 | **0.32×** |

#### W3c: `--uloc --dryness`

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Throughput (MiB/s) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 946.73 | 74.73 | 829.51 | 1060.59 | 78.2 | **1.00×** |
| `scc-blood-native` | 117.63 | 7.00 | 109.24 | 136.10 | 629.7 | **8.05×** |

#### W3d: `--no-duplicates` (`-d`, BLAKE2b-256 deduplication)

| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Throughput (MiB/s) | Speedup vs `scc-go` |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 162.42 | 14.31 | 139.67 | 177.56 | 456.0 | **1.00×** |
| `scc-blood-native` | 65.92 | 2.57 | 61.69 | 71.83 | 1123.5 | **2.46×** |

## 4. Peak RAM & CPU Utilization (GNU `time -v`, median of 3)

### W1 — `ref/scc` (default)

| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `scc-go` | **24.03** | 24,604 | 0.020 | 0.010 | 221% | 3,348 | 170 | 11 |
| `scc-go (1t)` | **22.94** | 23,492 | 0.010 | 0.010 | 100% | 2,779 | 66 | 9 |
| `scc-blood-native` | **4.86** | 4,980 | 0.000 | 0.000 | 360% | 842 | 207 | 11 |
| `scc-blood-native (-j 4)` | **4.33** | 4,432 | 0.000 | 0.000 | 220% | 479 | 22 | 7 |
| `scc-blood-native (--jobs 1)` | **4.12** | 4,224 | 0.000 | 0.000 | 88% | 344 | 1 | 2 |
| `scc-blood-generic` | **5.40** | 5,528 | 0.010 | 0.000 | 400% | 857 | 227 | 24 |
| `tokei` | **11.59** | 11,872 | 0.120 | 0.020 | 451% | 2,363 | 206 | 103 |

### W2 — `ref/scc/examples` (default)

| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `scc-go` | **97.59** | 99,928 | 0.030 | 0.080 | 152% | 23,700 | 253 | 35 |
| `scc-go (1t)` | **92.83** | 95,060 | 0.030 | 0.060 | 100% | 22,114 | 222 | 11 |
| `scc-blood-native` | **7.11** | 7,284 | 0.010 | 0.010 | 245% | 1,358 | 157 | 18 |
| `scc-blood-native (-j 4)` | **6.50** | 6,656 | 0.010 | 0.000 | 190% | 1,037 | 24 | 8 |
| `scc-blood-native (--jobs 1)` | **5.88** | 6,016 | 0.010 | 0.000 | 94% | 801 | 1 | 4 |
| `scc-blood-generic` | **7.77** | 7,960 | 0.010 | 0.010 | 309% | 1,398 | 158 | 22 |
| `tokei` | **8.96** | 9,180 | 0.060 | 0.010 | 307% | 1,595 | 203 | 63 |

### W3 — `large_6k` (default)

| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `scc-go` | **48.34** | 49,496 | 0.480 | 0.220 | 956% | 10,037 | 302 | 239 |
| `scc-go (4t)` | **33.34** | 34,136 | 0.200 | 0.120 | 338% | 5,762 | 108 | 58 |
| `scc-go (1t)` | **29.09** | 29,784 | 0.150 | 0.090 | 99% | 4,385 | 88 | 35 |
| `scc-blood-native` | **5.49** | 5,620 | 0.280 | 0.140 | 1306% | 915 | 171 | 147 |
| `scc-blood-native (-j 4)` | **3.88** | 3,968 | 0.160 | 0.080 | 379% | 397 | 25 | 45 |
| `scc-blood-native (--jobs 1)` | **3.62** | 3,712 | 0.130 | 0.070 | 97% | 197 | 1 | 67 |
| `scc-blood-generic` | **5.76** | 5,900 | 0.950 | 0.180 | 1158% | 956 | 146 | 384 |
| `tokei` | **12.08** | 12,372 | 2.710 | 0.280 | 1006% | 2,246 | 330 | 1,154 |

### W3 — `large_6k --uloc --dryness`

| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `scc-go` | **329.46** | 337,368 | 1.530 | 0.600 | 202% | 82,269 | 13,348 | 525 |
| `scc-blood-native` | **47.36** | 48,500 | 0.780 | 0.250 | 671% | 11,692 | 186 | 307 |
| `scc-blood-native (--jobs 1)` | **27.38** | 28,032 | 0.360 | 0.100 | 98% | 6,382 | 1 | 18 |

### W3 — `large_6k --no-duplicates` (`-d`)

| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `scc-go` | **40.99** | 41,976 | 1.680 | 0.270 | 1059% | 7,980 | 1,346 | 822 |
| `scc-blood-native` | **7.24** | 7,412 | 0.740 | 0.180 | 1224% | 1,352 | 214 | 241 |
| `scc-blood-native (--jobs 1)` | **3.88** | 3,968 | 0.260 | 0.080 | 98% | 313 | 1 | 48 |

## 4b. Hardware PMU Counters (`hyperfine 2.0.0` mean across runs)

### W1 — `ref/scc` (default)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 85.0M | 46.8M | **1.82** | 2.42M | 437.9K | 364.6K |
| `scc-go (1t)` | 80.8M | 36.8M | **2.20** | 1.92M | 269.1K | 306.3K |
| `scc-blood-native` | 28.0M | 17.4M | **1.61** | 0.64M | 181.3K | 196.3K |
| `scc-blood-native (-j 4)` | 27.1M | 14.0M | **1.94** | 0.47M | 93.9K | 175.5K |
| `scc-blood-native (--jobs 1)` | 26.8M | 13.2M | **2.03** | 0.41M | 52.9K | 163.5K |
| `scc-blood-generic` | 72.3M | 28.9M | **2.50** | 0.71M | 193.8K | 196.0K |
| `tokei` | 531.5M | 258.1M | **2.06** | 3.06M | 409.5K | 771.7K |

### W2 — `ref/scc/examples` (186 languages)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 165.8M | 97.3M | **1.70** | 5.97M | 795.6K | 635.7K |
| `scc-go (1t)` | 160.7M | 85.3M | **1.88** | 5.21M | 567.3K | 569.4K |
| `scc-blood-native` | 79.2M | 34.6M | **2.29** | 1.19M | 296.7K | 324.6K |
| `scc-blood-native (-j 4)` | 77.9M | 30.4M | **2.56** | 0.96M | 182.3K | 296.1K |
| `scc-blood-native (--jobs 1)` | 76.0M | 29.2M | **2.61** | 0.82M | 124.0K | 274.1K |
| `scc-blood-generic` | 119.0M | 43.8M | **2.72** | 1.24M | 305.3K | 331.6K |
| `tokei` | 327.9M | 143.5M | **2.28** | 1.72M | 285.5K | 379.3K |

### W3 — `large_6k` (default)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 1654.9M | 775.5M | **2.13** | 21.52M | 2563.1K | 1480.8K |
| `scc-go (4t)` | 1640.2M | 436.8M | **3.76** | 14.95M | 1462.7K | 1078.5K |
| `scc-go (1t)` | 1638.0M | 415.2M | **3.94** | 13.70M | 1029.4K | 907.3K |
| `scc-blood-native` | 888.9M | 426.6M | **2.08** | 12.38M | 1375.2K | 709.5K |
| `scc-blood-native (-j 4)` | 882.1M | 293.9M | **3.00** | 10.57M | 921.9K | 532.2K |
| `scc-blood-native (--jobs 1)` | 877.8M | 278.7M | **3.15** | 9.55M | 429.7K | 410.7K |
| `scc-blood-generic` | 3256.6M | 1286.6M | **2.53** | 16.36M | 1665.0K | 697.6K |
| `tokei` | 6715.7M | 3658.5M | **1.84** | 35.75M | 2781.6K | 7789.3K |

### W3 — `large_6k` (`--no-complexity --no-cocomo` vs `tokei`)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 1328.7M | 617.8M | **2.15** | 16.65M | 1942.9K | 1295.9K |
| `scc-blood-native` | 596.5M | 287.8M | **2.07** | 11.63M | 1146.9K | 486.6K |
| `tokei` | 6715.8M | 3671.6M | **1.83** | 35.38M | 2724.9K | 7730.3K |

### W3 — `large_6k` (`--uloc --dryness`)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 5602.0M | 2943.3M | **1.90** | 89.70M | 26132.8K | 9018.3K |
| `scc-blood-native` | 2059.1M | 1129.0M | **1.82** | 33.06M | 7075.3K | 2081.4K |

### W3 — `large_6k` (`--no-duplicates` / `-d`)

| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |
|---|---:|---:|---:|---:|---:|---:|
| `scc-go` | 4493.4M | 2249.5M | **2.00** | 34.44M | 4440.7K | 3327.6K |
| `scc-blood-native` | 2166.7M | 985.3M | **2.20** | 15.66M | 2064.5K | 804.5K |

## 5. Binary Sizes & SIMD (`objdump -d` AVX2 `ymm` / AVX-512 `zmm`)

| Binary | Raw Size | Stripped Size | AVX2 (`ymm`) insns | AVX-512 (`zmm`) insns | Build Time (s) |
|---|---:|---:|---:|---:|---:|
| `scc-go` (`bench/bin/scc-go`) | 24.484 MiB (25,673,431 B) | 16.975 MiB (17,799,904 B) | 4,043 | 496 | 0.23 |
| `scc-blood-generic` (`bench/bin/scc-blood-generic`) | 1.692 MiB (1,774,064 B) | 1.692 MiB (1,774,064 B) | 0 | 0 | 30.78 |
| `scc-blood-native` (`bench/bin/scc-blood-native`) | 1.619 MiB (1,697,608 B) | 1.619 MiB (1,697,608 B) | 9,694 | 0 | 26.90 |
| `tokei` (`tokei (nix devShell)`) | 5.958 MiB (6,247,496 B) | 4.582 MiB (4,804,376 B) | 1,003 | 0 | prebuilt |

## 6. Blood Native Micro-Benchmarks (`blood bench --samples 10 --hw`)

```text
name                                       median ns/iter  p95 ns/iter       MB/s  peak RSS  instr/iter  cyc/iter
-----------------------------------------------------------------------------------------------------------------
scc_blood.bench_blake2b_256                        7295.3       7496.9      561.5   2.3 MiB       64904     17703
scc_blood.bench_builtin_language_lookup            2822.2       2956.4          -   2.3 MiB       31318    7698.1
scc_blood.bench_count_lines                         534.6        566.2     7302.2   2.3 MiB      5089.0    1475.7
scc_blood.bench_count_stats_go                      21171        22260      568.7   2.4 MiB      202977     53936
scc_blood.bench_count_stats_notokens               2320.5       2533.3     3275.1   2.4 MiB       20208    6074.5
scc_blood.bench_count_stats_rust                    27263        29619      495.5   2.4 MiB      253302     70362
scc_blood.bench_decode_utf16_bom_miss                3.58         3.65  4752572.8   2.3 MiB       42.00      9.03
scc_blood.bench_determine_language_header          4835.2       4987.7      966.9   2.6 MiB       63864     13462
scc_blood.bench_gitignore_match                     894.2        951.5          -   2.4 MiB      9452.1    2363.4
scc_blood.bench_trie_match_rust                     263.4        273.4      269.5   2.3 MiB      3493.0     709.6
bench: 10 benchmarks (-O3)
```

> Note: External `perf stat` skipped (perf binary not installed in devShell); HW PMU counters (instructions, cycles, IPC, branch misses, L1d, dTLB) are captured via `blood profile` and `blood bench --hw`.

## 7. Heap Allocations & PMU Hotspots (`blood profile scc_blood.main --alloc`)

### W1 — `ref/scc`

- **Run**: `run (med of 5 +1w): wall 7.63ms  instrumentation rss 5.1MiB  text 1.3MiB  stripped 1.6MiB  load 8.85/16`
- **PMU**: `pmu: insns 32.89M  cycles 21.70M  ipc 1.52  br-miss 206.0K  l1d 195.4K  dtlb 5.6K  llc n/a`
- **Stalls & Mem**: `stalls & mem: fe 21.9%  be 0.0%  stlf 140.8K  allocs 2.3K  buf-copies 21  regime=FRONTEND_BOUND`
- **Alloc Summary**: `ALLOC: allocs 2.3K  bytes 2.1MiB (946.4 B/alloc)  buf-copies 21  runtime-sites=15  static-relocs=15`
- **Retained at Exit**: `retain (exit): slab mapped 16.0MiB (kept 0B)  arena heap 0B (peak 0B)  region 0B (peak 0B)`

**Top Runtime Allocation Sites:**
```text
1.3MiB  29x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)
256.1KiB  16x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)  <- scc_blood_scc_blood.WorkerState.new
105.2KiB  12x  elem=24B  std.buf.reserve (std/vec.blood:42)  <- std.reindex_6ff4c317e2008614946116bbc110444d0541ebff1737360a9a57
60.1KiB  592x  elem=24B  std.Vec.push (std/vec.blood:240)  <- scc_blood_scc_blood.register_detection_keys
54.9KiB  5x  elem=864B  std.map_init_first (std/map.blood:139)  <- std.map_init_first_a1ea8b7fa7edebdbe084899451bfb11f4076be24b4d79
34.1KiB  16x  elem=400B  scc_blood:scc_blood.ensure_lang_bucket (src/metrics.blood:510)  <- scc_blood_scc_blood.ensure_lang_bucket
29.0KiB  456x  elem=24B  scc_blood:scc_blood.read_str_list (src/languages_data.blood:289)  <- scc_blood_scc_blood.read_str_list
23.7KiB  27x  elem=28B  scc_blood:scc_blood.trie_get_or_insert_child (src/trie.blood:156)  <- scc_blood_scc_blood.trie_get_or_insert_child
21.4KiB  24x  elem=32B  std.push_entry (std/sys/fs/stat.blood:423)  <- std.push_packed
17.1KiB  16x  elem=32B  scc_blood:scc_blood.process_dir_task_parallel (src/lib.blood:744)  <- scc_blood_scc_blood.process_dir_task_parallel_377a6df269a865a1ec
15.9KiB  7x  elem=32B  scc_blood:scc_blood.process_dir_task_parallel (src/lib.blood:828)  <- scc_blood_scc_blood.process_dir_task_parallel_377a6df269a865a1ec
12.3KiB  3x  elem=400B  scc_blood:scc_blood.SummaryTotals.merge (src/metrics.blood:652)  <- scc_blood_scc_blood.SummaryTotals.merge
```

**Top Static Findings:**
```text
1. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=0)
2. LoopTrap std.sort_indexed_core (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=3)
3. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=35: __blood_trap_bounds (bir_checked=0)
```

### W2 — `ref/scc/examples`

- **Run**: `run (med of 5 +1w): wall 12.53ms  instrumentation rss 7.2MiB  text 1.3MiB  stripped 1.6MiB  load 7.44/16`
- **PMU**: `pmu: insns 85.45M  cycles 38.91M  ipc 2.20  br-miss 358.7K  l1d 374.5K  dtlb 6.9K  llc n/a`
- **Stalls & Mem**: `stalls & mem: fe 18.4%  be 0.0%  stlf 593.2K  allocs 9.0K  buf-copies 406  regime=COMPUTE_BOUND`
- **Alloc Summary**: `ALLOC: allocs 9.0K  bytes 5.8MiB (674.6 B/alloc)  buf-copies 406  runtime-sites=15  static-relocs=15`
- **Retained at Exit**: `retain (exit): slab mapped 16.0MiB (kept 0B)  arena heap 0B (peak 0B)  region 0B (peak 0B)`

**Top Runtime Allocation Sites:**
```text
1.5MiB  8x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)
1.1MiB  611x  elem=28B  scc_blood:scc_blood.trie_get_or_insert_child (src/trie.blood:156)  <- scc_blood_scc_blood.trie_get_or_insert_child
552.3KiB  32x  elem=1024B  scc_blood:scc_blood.trie_get_or_insert_child (src/trie.blood:176)  <- scc_blood_scc_blood.trie_get_or_insert_child
339.3KiB  10x  elem=864B  std.buf.reserve (std/vec.blood:42)  <- std.reindex_8e323290d68b040ec3f00e706c150629e8f0afecf25a24fae59d
256.1KiB  16x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)  <- scc_blood_scc_blood.WorkerState.new
247.6KiB  41x  elem=400B  scc_blood:scc_blood.ensure_lang_bucket (src/metrics.blood:510)  <- scc_blood_scc_blood.ensure_lang_bucket
199.8KiB  7x  elem=400B  scc_blood:scc_blood.SummaryTotals.merge (src/metrics.blood:652)  <- scc_blood_scc_blood.SummaryTotals.merge
164.9KiB  151x  elem=32B  scc_blood:scc_blood.re_push (src/regex.blood:238)  <- scc_blood_scc_blood.re_parse_atom
135.5KiB  1070x  elem=24B  scc_blood:scc_blood.read_str_list (src/languages_data.blood:289)  <- scc_blood_scc_blood.read_str_list
134.0KiB  133x  elem=1024B  scc_blood:scc_blood.trie_get_or_insert_child (src/trie.blood:174)  <- scc_blood_scc_blood.trie_get_or_insert_child
131.7KiB  12x  elem=864B  std.map_init_first (std/map.blood:139)  <- std.map_init_first_a1ea8b7fa7edebdbe084899451bfb11f4076be24b4d79
105.4KiB  2248x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)  <- scc_blood_scc_blood.fmt_i64_loc
```

**Top Static Findings:**
```text
1. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=0)
2. LoopTrap std.sort_indexed_core (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=3)
3. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=35: __blood_trap_bounds (bir_checked=0)
```

### W3 — `<large_6k>`

- **Run**: `run (med of 3 +1w): wall 45.51ms  instrumentation rss 5.2MiB  text 1.3MiB  stripped 1.6MiB  load 7.01/16`
- **PMU**: `pmu: insns 1.083B  cycles 562.13M  ipc 1.93  br-miss 795.9K  l1d 5.48M  dtlb 25.1K  llc n/a`
- **Stalls & Mem**: `stalls & mem: fe 10.0%  be 0.0%  stlf 3.21M  allocs 19.4K  buf-copies 725  regime=MIXED`
- **Alloc Summary**: `ALLOC: allocs 19.4K  bytes 4.7MiB (255.7 B/alloc)  buf-copies 725  runtime-sites=15  static-relocs=15`
- **Retained at Exit**: `retain (exit): slab mapped 16.0MiB (kept 0B)  arena heap 0B (peak 0B)  region 0B (peak 0B)`

**Top Runtime Allocation Sites:**
```text
722.0KiB  47x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)
505.8KiB  2578x  elem=32B  std.push_entry (std/sys/fs/stat.blood:423)  <- std.push_packed
490.1KiB  652x  elem=32B  scc_blood:scc_blood.re_push (src/regex.blood:238)  <- scc_blood_scc_blood.re_parse_atom
379.9KiB  2006x  elem=32B  scc_blood:scc_blood.process_dir_task_parallel (src/lib.blood:744)  <- scc_blood_scc_blood.process_dir_task_parallel_377a6df269a865a1ec
315.4KiB  276x  elem=160B  scc_blood:scc_blood.process_dir_task_parallel (src/lib.blood:765)  <- scc_blood_scc_blood.process_dir_task_parallel_377a6df269a865a1ec
256.1KiB  16x  elem=1B  std.bytes.Bytes.with_capacity (std/bytes.blood:46)  <- scc_blood_scc_blood.WorkerState.new
238.5KiB  70x  elem=32B  scc_blood:scc_blood.re_push (src/regex.blood:238)  <- scc_blood_scc_blood.re_parse_concat
206.1KiB  580x  elem=12B  scc_blood:scc_blood.emit_node (src/regex.blood:644)  <- scc_blood_scc_blood.emit_node
183.9KiB  46x  elem=400B  scc_blood:scc_blood.ensure_lang_bucket (src/metrics.blood:510)  <- scc_blood_scc_blood.ensure_lang_bucket
137.1KiB  750x  elem=4B  scc_blood:scc_blood.regex_exec (src/regex.blood:850)  <- scc_blood_scc_blood.regex_exec
126.7KiB  575x  elem=32B  scc_blood:scc_blood.process_dir_task_parallel (src/lib.blood:742)  <- scc_blood_scc_blood.process_dir_task_parallel_377a6df269a865a1ec
105.2KiB  12x  elem=24B  std.buf.reserve (std/vec.blood:42)  <- std.reindex_6ff4c317e2008614946116bbc110444d0541ebff1737360a9a57
```

**Top Static Findings:**
```text
1. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=0)
2. LoopTrap std.sort_indexed_core (std/slice.blood) count=37: __blood_trap_bounds (bir_checked=3)
3. LoopTrap std.sort_indexed_by_with (std/slice.blood) count=35: __blood_trap_bounds (bir_checked=0)
```
