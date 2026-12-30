#!/usr/bin/env python3
"""Comparative benchmark suite: Go scc vs Blood scc-blood vs Rust tokei.

Run inside `nix develop`:
    python3 bench/run_benchmarks.py

Produces:
    - bench/bin/scc-go
    - bench/bin/scc-blood-generic
    - bench/bin/scc-blood-native
    - bench/results.json
    - bench/results.md

All builds and benchmarks execute sequentially (zero CPU contention).
Cleans up /tmp/scc-blood-large-6k and all temporary scratch files on exit.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent
BIN_DIR = BENCH_DIR / "bin"
REF_SCC_DIR = REPO_ROOT / "ref" / "scc"
LARGE_CORPUS_DIR = Path("/tmp/scc-blood-large-6k")
RESULTS_JSON = BENCH_DIR / "results.json"
RESULTS_STEP3_JSON = BENCH_DIR / "results_step3.json"
RESULTS_MD = BENCH_DIR / "results.md"

SCC_GO = BIN_DIR / "scc-go"
SCC_BLOOD_GENERIC = BIN_DIR / "scc-blood-generic"
SCC_BLOOD_NATIVE = BIN_DIR / "scc-blood-native"

YMM_RE = re.compile(r"\bymm\d+\b")
ZMM_RE = re.compile(r"\bzmm\d+\b")

ISA_FLAGS_OF_INTEREST = (
    "sse4_1", "sse4_2", "avx", "avx2", "fma", "bmi1", "bmi2",
    "popcnt", "aes", "vaes", "sha_ni", "avx512f", "avx512bw", "avx512vl",
)


def base_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["LANG"] = "en_US.UTF-8"
    env["LC_ALL"] = "en_US.UTF-8"
    env.pop("SCC_CONFIG_PATH", None)
    if extra:
        env.update(extra)
    return env


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path = REPO_ROOT,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env if env is not None else base_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (rc={proc.returncode}): {' '.join(cmd)}\n"
            f"--- stdout ---\n{proc.stdout[-2000:]}\n--- stderr ---\n{proc.stderr[-2000:]}"
        )
    return proc


def sanitize_text(text: str) -> str:
    """Strip repo absolute paths, temp corpus paths, usernames, and hostnames."""
    out = text
    out = out.replace(str(LARGE_CORPUS_DIR), "<large_6k>")
    out = out.replace(str(REPO_ROOT) + "/", "")
    out = out.replace(str(REPO_ROOT), "<repo>")
    home = os.environ.get("HOME", "")
    if home:
        out = out.replace(home, "<home>")
    try:
        user = getpass.getuser()
        if user and len(user) >= 3:
            out = re.sub(rf"/home/{re.escape(user)}\b", "<home>", out)
    except Exception:
        pass
    host = socket.gethostname()
    if host and len(host) >= 3:
        out = out.replace(host, "<host>")
    return out


def collect_environment(tokei_bin: Path, time_bin: Path) -> dict[str, Any]:
    lscpu_out = run_cmd(["lscpu"], check=False).stdout
    cpu_model = ""
    logical_cpus = os.cpu_count() or 1
    cores_per_socket = 0
    sockets = 1
    threads_per_core = 1
    flags_set: set[str] = set()
    for line in lscpu_out.splitlines():
        if ":" not in line:
            continue
        k, v = [p.strip() for p in line.split(":", 1)]
        if k == "Model name":
            cpu_model = v
        elif k == "CPU(s)":
            try:
                logical_cpus = int(v)
            except ValueError:
                pass
        elif k == "Core(s) per socket":
            try:
                cores_per_socket = int(v)
            except ValueError:
                pass
        elif k == "Socket(s)":
            try:
                sockets = int(v)
            except ValueError:
                pass
        elif k == "Thread(s) per core":
            try:
                threads_per_core = int(v)
            except ValueError:
                pass
        elif k == "Flags":
            flags_set = set(v.split())

    physical_cores = cores_per_socket * sockets if cores_per_socket else logical_cpus

    mem_total_kib = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                mem_total_kib = int(line.split()[1])
                break

    paranoid_path = Path("/proc/sys/kernel/perf_event_paranoid")
    perf_paranoid = paranoid_path.read_text().strip() if paranoid_path.is_file() else "unknown"

    os_kernel = run_cmd(["uname", "-srmo"], check=False).stdout.strip()
    go_ver = run_cmd(["go", "version"]).stdout.strip()
    blood_ver = run_cmd(["blood", "--version"]).stdout.strip()
    tokei_ver = run_cmd([str(tokei_bin), "--version"]).stdout.strip()
    hyperfine_ver = run_cmd(["hyperfine", "--version"]).stdout.strip()
    time_ver = run_cmd([str(time_bin), "--version"]).stdout.splitlines()[0].strip()
    py_ver = f"Python {platform.python_version()}"
    scc_go_ver = run_cmd([str(SCC_GO), "--version"]).stdout.strip()
    scc_blood_ver = run_cmd([str(SCC_BLOOD_NATIVE), "--version"]).stdout.strip()

    return {
        "cpu_model": cpu_model,
        "physical_cores": physical_cores,
        "logical_threads": logical_cpus,
        "threads_per_core": threads_per_core,
        "arch": platform.machine(),
        "isa_flags": [f for f in ISA_FLAGS_OF_INTEREST if f in flags_set],
        "ram_gib": round(mem_total_kib / (1024 * 1024), 2),
        "os_kernel": os_kernel,
        "perf_event_paranoid": perf_paranoid,
        "tools": {
            "go": go_ver,
            "blood": blood_ver,
            "tokei": tokei_ver,
            "hyperfine": hyperfine_ver,
            "gnu_time": time_ver,
            "python": py_ver,
            "scc_go": scc_go_ver,
            "scc_blood": scc_blood_ver,
        },
    }


def build_targets() -> dict[str, float]:
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    print("[1/7] Building scc-go, scc-blood-generic, and scc-blood-native sequentially...")

    t0 = time.monotonic()
    run_cmd(["go", "build", "-o", str(SCC_GO), "."], cwd=REF_SCC_DIR)
    timings["scc-go"] = round(time.monotonic() - t0, 3)
    print(f"  built bench/bin/scc-go ({timings['scc-go']:.2f}s)")

    t0 = time.monotonic()
    run_cmd(
        [
            "blood", "build", "--release", "--opt", "3", "--lto", "full",
            "-o", str(SCC_BLOOD_GENERIC),
        ],
        cwd=REPO_ROOT,
        env=base_env({"BLOOD_CPU": "generic"}),
    )
    timings["scc-blood-generic"] = round(time.monotonic() - t0, 3)
    print(f"  built bench/bin/scc-blood-generic ({timings['scc-blood-generic']:.2f}s)")

    t0 = time.monotonic()
    run_cmd(
        [
            "blood", "build", "--release", "--opt", "3", "--lto", "full",
            "-o", str(SCC_BLOOD_NATIVE),
        ],
        cwd=REPO_ROOT,
        env=base_env({"NIX_ENFORCE_NO_NATIVE": "0", "BLOOD_CPU": "native"}),
    )
    timings["scc-blood-native"] = round(time.monotonic() - t0, 3)
    print(f"  built bench/bin/scc-blood-native ({timings['scc-blood-native']:.2f}s)")

    return timings


def inspect_binary(name: str, path: Path, display_path: str) -> dict[str, Any]:
    raw_bytes = path.stat().st_size

    # Strip a temporary copy so original executable (and /nix/store) is untouched
    fd, tmp_name = tempfile.mkstemp(prefix="scc-blood-strip-", dir="/tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    stripped_bytes: int | None = None
    try:
        shutil.copy2(path, tmp_path)
        os.chmod(tmp_path, 0o755)
        res = run_cmd(["strip", "--strip-all", str(tmp_path)], check=False)
        if res.returncode == 0:
            stripped_bytes = tmp_path.stat().st_size
        else:
            res2 = run_cmd(["strip", str(tmp_path)], check=False)
            if res2.returncode == 0:
                stripped_bytes = tmp_path.stat().st_size
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    # Count AVX2 (ymm) and AVX-512 (zmm) instruction references via objdump -d
    ymm_lines = 0
    zmm_lines = 0
    proc = subprocess.Popen(
        ["objdump", "-d", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        if "ymm" in line and YMM_RE.search(line):
            ymm_lines += 1
        if "zmm" in line and ZMM_RE.search(line):
            zmm_lines += 1
    proc.wait()

    return {
        "name": name,
        "path": display_path,
        "raw_bytes": raw_bytes,
        "raw_mib": round(raw_bytes / (1024 * 1024), 3),
        "stripped_bytes": stripped_bytes,
        "stripped_mib": round(stripped_bytes / (1024 * 1024), 3) if stripped_bytes is not None else None,
        "ymm_insns": ymm_lines,
        "zmm_insns": zmm_lines,
    }


def run_parity_gate(large_dir: Path) -> dict[str, Any]:
    print("[2/7] Running mandatory parity gates (68/68 baselines + large_6k 0-diff parity)...")
    parity: dict[str, Any] = {}

    # 1. 68/68 baseline parity for generic, native parallel, and native --jobs 1
    for label, binary in (
        ("scc-blood-generic", SCC_BLOOD_GENERIC),
        ("scc-blood-native", SCC_BLOOD_NATIVE),
    ):
        proc = run_cmd([sys.executable, str(BENCH_DIR / "verify_parity.py"), "--verify", str(binary)])
        summary_line = [ln for ln in proc.stdout.splitlines() if "Parity summary:" in ln][-1]
        assert "68/68 passed, 0 failed" in summary_line, f"{label} parity failed: {summary_line}"
        parity[label] = {"baselines_68": "68/68 passed", "summary": sanitize_text(summary_line)}
        print(f"  PASS {label}: {sanitize_text(summary_line)}")

    # --jobs 1 wrapper
    fd, wrapper_name = tempfile.mkstemp(prefix="scc-blood-1t-", dir="/tmp")
    os.close(fd)
    wrapper_path = Path(wrapper_name)
    try:
        wrapper_path.write_text(f'#!/bin/sh\nexec "{SCC_BLOOD_NATIVE}" --jobs 1 "$@"\n', encoding="utf-8")
        os.chmod(wrapper_path, 0o755)
        proc = run_cmd([sys.executable, str(BENCH_DIR / "verify_parity.py"), "--verify", str(wrapper_path)])
        summary_line = [ln for ln in proc.stdout.splitlines() if "Parity summary:" in ln][-1]
        assert "68/68 passed, 0 failed" in summary_line, f"scc-blood-native --jobs 1 failed: {summary_line}"
        parity["scc-blood-native-1t"] = {
            "baselines_68": "68/68 passed",
            "summary": sanitize_text(summary_line.replace(str(wrapper_path), "bench/bin/scc-blood-native --jobs 1")),
        }
        print(f"  PASS scc-blood-native (--jobs 1): 68/68 passed")
    finally:
        if wrapper_path.exists():
            wrapper_path.unlink()

    # 2. Exact 0-diff parity between scc-go and scc-blood-native on 6,000-file large_6k
    large_checks: dict[str, Any] = {}
    modes: list[tuple[str, list[str]]] = [
        ("default", []),
        ("no_cx_no_cocomo", ["--no-complexity", "--no-cocomo"]),
        ("uloc_dryness", ["--uloc", "--dryness"]),
        ("no_duplicates", ["--no-duplicates"]),
    ]
    for mode_name, extra_flags in modes:
        go_json = json.loads(
            run_cmd([str(SCC_GO), *extra_flags, "--format", "json", str(large_dir)]).stdout
        )
        bl_json = json.loads(
            run_cmd([str(SCC_BLOOD_NATIVE), *extra_flags, "--format", "json", str(large_dir)]).stdout
        )
        if go_json != bl_json:
            raise RuntimeError(
                f"large_6k JSON mismatch in mode {mode_name}!\n"
                f"go langs={[x['Name'] for x in go_json]}\nbl langs={[x['Name'] for x in bl_json]}"
            )

        go_tab = run_cmd([str(SCC_GO), *extra_flags, "--format", "tabular", str(large_dir)]).stdout
        bl_tab = run_cmd([str(SCC_BLOOD_NATIVE), *extra_flags, "--format", "tabular", str(large_dir)]).stdout
        if go_tab != bl_tab:
            raise RuntimeError(
                f"large_6k tabular mismatch in mode {mode_name}!\n"
                f"--- go ---\n{go_tab}\n--- blood ---\n{bl_tab}"
            )

        totals = {
            "languages": len(go_json),
            "files": sum(x["Count"] for x in go_json),
            "lines": sum(x["Lines"] for x in go_json),
            "blanks": sum(x["Blank"] for x in go_json),
            "comments": sum(x["Comment"] for x in go_json),
            "code": sum(x["Code"] for x in go_json),
            "complexity": sum(x["Complexity"] for x in go_json),
            "bytes": sum(x["Bytes"] for x in go_json),
            "uloc_sum_per_lang": sum(x["ULOC"] for x in go_json),
        }
        large_checks[mode_name] = {
            "json_diff": 0,
            "tabular_diff": 0,
            "totals": totals,
        }
        print(
            f"  PASS large_6k [{mode_name}]: 0-diff JSON + tabular "
            f"({totals['languages']} langs, {totals['files']} files, {totals['lines']:,} lines, "
            f"{totals['code']:,} code, {totals['complexity']:,} cx)"
        )

    parity["large_6k"] = large_checks
    return parity


def run_hyperfine_single(
    label: str,
    cmd_str: str,
    *,
    warmup: int,
    min_runs: int,
    extra_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    fd, export_name = tempfile.mkstemp(prefix="scc-blood-hf-", suffix=".json", dir="/tmp")
    os.close(fd)
    export_path = Path(export_name)
    try:
        run_cmd(
            [
                "hyperfine",
                "-N",
                "--warmup", str(warmup),
                "--min-runs", str(min_runs),
                "--export-json", str(export_path),
                cmd_str,
            ],
            cwd=REPO_ROOT,
            env=base_env(extra_env),
        )
        raw_doc = json.loads(export_path.read_text(encoding="utf-8"))
        data = raw_doc["results"][0]
        if raw_doc.get("schema_version") == 2 and "summary" in data:
            s = data["summary"]
            wt = s["time_wall_clock"]
            tu = s.get("time_user", {})
            ts = s.get("time_system", {})
            tc = s.get("time_cpu", {})
            mem = s.get("memory_peak_resident", {})
            cyc = s.get("cpu_cycles", {})
            ins = s.get("instructions", {})
            cref = s.get("cache_references", {})
            cmiss = s.get("cache_misses", {})
            bmiss = s.get("branch_misses", {})
            cycles_mean = cyc.get("mean")
            insns_mean = ins.get("mean")
            ipc = round(insns_mean / cycles_mean, 2) if (cycles_mean and insns_mean) else None
            return {
                "label": label,
                "mean_s": wt["mean"],
                "stddev_s": wt.get("stddev") or 0.0,
                "median_s": wt["median"],
                "min_s": wt["min"],
                "max_s": wt["max"],
                "user_s": tu.get("mean", 0.0),
                "system_s": ts.get("mean", 0.0),
                "cpu_s": tc.get("mean", 0.0),
                "hf_rss_mib": round(mem["mean"] / (1024 * 1024), 2) if "mean" in mem else None,
                "cpu_cycles": int(round(cycles_mean)) if cycles_mean is not None else None,
                "instructions": int(round(insns_mean)) if insns_mean is not None else None,
                "ipc": ipc,
                "cache_references": int(round(cref["mean"])) if "mean" in cref else None,
                "cache_misses": int(round(cmiss["mean"])) if "mean" in cmiss else None,
                "branch_misses": int(round(bmiss["mean"])) if "mean" in bmiss else None,
                "runs": wt.get("count", len(data.get("measurements", []))),
            }
        return {
            "label": label,
            "mean_s": data["mean"],
            "stddev_s": data.get("stddev") or 0.0,
            "median_s": data["median"],
            "min_s": data["min"],
            "max_s": data["max"],
            "user_s": data.get("user", 0.0),
            "system_s": data.get("system", 0.0),
            "runs": len(data.get("times", [])),
        }
    finally:
        if export_path.exists():
            export_path.unlink()


def parse_gnu_time_v(stderr: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for line in stderr.splitlines():
        line = line.strip()
        if ": " not in line:
            continue
        k, v = line.split(": ", 1)
        k = k.strip()
        v = v.strip()
        if k == "User time (seconds)":
            out["user_s"] = float(v)
        elif k == "System time (seconds)":
            out["sys_s"] = float(v)
        elif k == "Percent of CPU this job got":
            raw_pct = v.rstrip("%")
            out["cpu_pct"] = int(raw_pct) if raw_pct.isdigit() else 0
        elif k == "Elapsed (wall clock) time (h:mm:ss or m:ss)":
            parts = v.split(":")
            if len(parts) == 2:
                out["wall_s"] = int(parts[0]) * 60 + float(parts[1])
            elif len(parts) == 3:
                out["wall_s"] = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        elif k == "Maximum resident set size (kbytes)":
            out["max_rss_kib"] = int(v)
        elif k == "Major (requiring I/O) page faults":
            out["major_faults"] = int(v)
        elif k == "Minor (reclaiming a frame) page faults":
            out["minor_faults"] = int(v)
        elif k == "Voluntary context switches":
            out["voluntary_cs"] = int(v)
        elif k == "Involuntary context switches":
            out["involuntary_cs"] = int(v)
    return out


def measure_time_v(
    time_bin: Path,
    label: str,
    argv: list[str],
    *,
    repeats: int = 3,
    extra_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    samples: list[dict[str, Any]] = []
    # 1 warmup run so cache is warm
    run_cmd(argv, cwd=REPO_ROOT, env=base_env(extra_env))
    for _ in range(repeats):
        proc = run_cmd([str(time_bin), "-v", *argv], cwd=REPO_ROOT, env=base_env(extra_env))
        samples.append(parse_gnu_time_v(proc.stderr))

    med_rss_kib = int(statistics.median(s["max_rss_kib"] for s in samples))
    return {
        "label": label,
        "max_rss_kib": med_rss_kib,
        "max_rss_mib": round(med_rss_kib / 1024.0, 2),
        "user_s": round(statistics.median(s["user_s"] for s in samples), 4),
        "sys_s": round(statistics.median(s["sys_s"] for s in samples), 4),
        "wall_s": round(statistics.median(s["wall_s"] for s in samples), 4),
        "cpu_pct": int(statistics.median(s["cpu_pct"] for s in samples)),
        "minor_faults": int(statistics.median(s["minor_faults"] for s in samples)),
        "major_faults": int(statistics.median(s["major_faults"] for s in samples)),
        "voluntary_cs": int(statistics.median(s["voluntary_cs"] for s in samples)),
        "involuntary_cs": int(statistics.median(s["involuntary_cs"] for s in samples)),
        "repeats": repeats,
    }


def run_workload_group(
    name: str,
    entries: list[tuple[str, str, dict[str, str] | None]],
    *,
    warmup: int,
    min_runs: int,
    ref_label: str = "scc-go",
    corpus_bytes: int | None = None,
) -> list[dict[str, Any]]:
    print(f"  running hyperfine group: {name} ({len(entries)} targets, warmup={warmup}, min_runs={min_runs})")
    rows: list[dict[str, Any]] = []
    for label, cmd_str, extra_env in entries:
        res = run_hyperfine_single(label, cmd_str, warmup=warmup, min_runs=min_runs, extra_env=extra_env)
        rows.append(res)

    ref_mean = next(r["mean_s"] for r in rows if r["label"] == ref_label)
    for r in rows:
        r["speedup_vs_go"] = round(ref_mean / r["mean_s"], 2) if r["mean_s"] > 0 else 0.0
        r["mean_ms"] = round(r["mean_s"] * 1000.0, 2)
        r["stddev_ms"] = round(r["stddev_s"] * 1000.0, 2)
        r["min_ms"] = round(r["min_s"] * 1000.0, 2)
        r["max_ms"] = round(r["max_s"] * 1000.0, 2)
        if corpus_bytes is not None and r["mean_s"] > 0:
            r["throughput_mib_s"] = round((corpus_bytes / (1024 * 1024)) / r["mean_s"], 1)
        print(
            f"    {r['label']:<28} mean={r['mean_ms']:7.2f} ms ± {r['stddev_ms']:5.2f} ms  "
            f"({r['speedup_vs_go']:.2f}x vs scc-go)"
        )
    return rows


def run_blood_microbenches() -> dict[str, Any]:
    print("[5/7] Running Blood native micro-benchmarks (blood bench --samples 10 --hw)...")
    env = base_env({"NIX_ENFORCE_NO_NATIVE": "0", "BLOOD_CPU": "native"})
    hw_enabled = True
    proc = run_cmd(["blood", "bench", "--samples", "10", "--hw"], cwd=REPO_ROOT, env=env, check=False)
    if proc.returncode != 0:
        hw_enabled = False
        proc = run_cmd(["blood", "bench", "--samples", "10"], cwd=REPO_ROOT, env=env, check=True)
    raw = sanitize_text((proc.stdout + "\n" + proc.stderr).strip())
    lines = [ln for ln in raw.splitlines() if ln.strip() and not ln.startswith("warning: Git tree")]
    return {
        "hw_counters_enabled": hw_enabled,
        "output_lines": lines,
    }


def parse_blood_profile_alloc(raw_text: str) -> dict[str, Any]:
    text = sanitize_text(raw_text)
    lines = [ln for ln in text.splitlines() if not ln.startswith("warning: Git tree")]

    run_line = next((ln.strip() for ln in lines if ln.strip().startswith("run ")), "")
    pmu_line = next((ln.strip() for ln in lines if ln.strip().startswith("pmu:")), "")
    stalls_line = next((ln.strip() for ln in lines if ln.strip().startswith("stalls & mem:")), "")
    retain_line = next((ln.strip() for ln in lines if ln.strip().startswith("retain ")), "")
    alloc_summary = next((ln.strip() for ln in lines if ln.strip().startswith("ALLOC:")), "")

    runtime_sites: list[str] = []
    findings: list[str] = []
    mode = ""
    for ln in lines:
        s = ln.strip()
        if s.startswith("RUNTIME ALLOC SITES"):
            mode = "sites"
            continue
        if s.startswith("STATIC ALLOC RELOCS"):
            mode = "relocs"
            continue
        if s.startswith("FINDINGS"):
            mode = "findings"
            continue
        if s.startswith("ALLOC:") or s.startswith("STATIC FUNCTIONS"):
            mode = ""
            continue
        if mode == "sites" and s:
            runtime_sites.append(s)
        elif mode == "findings" and s and not s.startswith("fix:") and not s.startswith("..."):
            findings.append(s)

    scc_loop_traps = 0
    for f in findings:
        if "LoopTrap scc_blood." in f:
            m_cnt = re.search(r"count=(\d+)", f)
            scc_loop_traps += int(m_cnt.group(1)) if m_cnt else 1

    return {
        "run_line": run_line,
        "pmu_line": pmu_line,
        "stalls_line": stalls_line,
        "retain_line": retain_line,
        "alloc_summary": alloc_summary,
        "scc_blood_loop_traps": scc_loop_traps,
        "top_runtime_sites": runtime_sites[:12],
        "top_findings": findings[:8],
    }


def run_blood_profiles(large_dir: Path) -> dict[str, Any]:
    print("[6/7] Running blood profile scc_blood.main --alloc across W1, W2, W3...")
    env = base_env({"NIX_ENFORCE_NO_NATIVE": "0", "BLOOD_CPU": "native"})
    profiles: dict[str, Any] = {}
    targets = [
        ("W1_refscc", ["ref/scc"]),
        ("W2_examples", ["ref/scc/examples"]),
        ("W3_large_6k", [str(large_dir)]),
    ]
    for key, target_args in targets:
        # Use --runs 3 --warmup 1 on large_6k to keep runtime crisp while retaining exact deterministic alloc counts
        runs_args = ["--runs", "3", "--warmup", "1"] if key == "W3_large_6k" else ["--runs", "5", "--warmup", "1"]
        proc = run_cmd(
            ["blood", "profile", "scc_blood.main", "--alloc", *runs_args, "--", *target_args],
            cwd=REPO_ROOT,
            env=env,
        )
        parsed = parse_blood_profile_alloc(proc.stdout + "\n" + proc.stderr)
        profiles[key] = parsed
        print(f"  profiled {key}: {parsed['alloc_summary']} | {parsed['pmu_line']}")
    return profiles


def probe_perf_stat(large_dir: Path, tokei_bin: Path) -> dict[str, Any]:
    perf_bin = shutil.which("perf")
    if not perf_bin:
        return {"available": False, "reason": "perf binary not installed in devShell"}
    probe = run_cmd(
        [perf_bin, "stat", "-e", "cycles,instructions,branches,branch-misses", "--", str(SCC_BLOOD_NATIVE), "ref/scc"],
        check=False,
    )
    if probe.returncode != 0:
        return {
            "available": False,
            "reason": sanitize_text(probe.stderr.strip().splitlines()[-1] if probe.stderr.strip() else "blocked"),
        }
    results: dict[str, str] = {}
    for label, cmd in (
        ("scc-go", [str(SCC_GO), str(large_dir)]),
        ("scc-blood-native", [str(SCC_BLOOD_NATIVE), str(large_dir)]),
        ("tokei", [str(tokei_bin), str(large_dir)]),
    ):
        p = run_cmd(
            [perf_bin, "stat", "-e", "cycles,instructions,branches,branch-misses,cache-misses", "--", *cmd],
            check=False,
        )
        results[label] = sanitize_text(p.stderr.strip())
    return {"available": True, "w3_large_6k": results}


def fmt_hf_table(rows: list[dict[str, Any]], *, show_throughput: bool = False) -> list[str]:
    if show_throughput:
        lines = [
            "| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Throughput (MiB/s) | Speedup vs `scc-go` |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            lines.append(
                f"| `{r['label']}` | {r['mean_ms']:.2f} | {r['stddev_ms']:.2f} | "
                f"{r['min_ms']:.2f} | {r['max_ms']:.2f} | {r.get('throughput_mib_s', 0.0):.1f} | **{r['speedup_vs_go']:.2f}×** |"
            )
    else:
        lines = [
            "| Target | Mean (ms) | Stddev (ms) | Min (ms) | Max (ms) | Speedup vs `scc-go` |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            lines.append(
                f"| `{r['label']}` | {r['mean_ms']:.2f} | {r['stddev_ms']:.2f} | "
                f"{r['min_ms']:.2f} | {r['max_ms']:.2f} | **{r['speedup_vs_go']:.2f}×** |"
            )
    return lines


def fmt_rss_table(rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| Target | Peak RSS (MiB) | Peak RSS (KiB) | User (s) | Sys (s) | CPU % | Minor Faults | Vol CS | Invol CS |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['label']}` | **{r['max_rss_mib']:.2f}** | {r['max_rss_kib']:,} | "
            f"{r['user_s']:.3f} | {r['sys_s']:.3f} | {r['cpu_pct']}% | "
            f"{r['minor_faults']:,} | {r['voluntary_cs']:,} | {r['involuntary_cs']:,} |"
        )
    return lines


def fmt_hw_table(rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| Target | Instructions | Cycles | IPC | Cache Refs | Cache Misses | Branch Misses |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        ins = f"{r['instructions'] / 1e6:.1f}M" if r.get("instructions") is not None else "n/a"
        cyc = f"{r['cpu_cycles'] / 1e6:.1f}M" if r.get("cpu_cycles") is not None else "n/a"
        ipc = f"{r['ipc']:.2f}" if r.get("ipc") is not None else "n/a"
        cref = f"{r['cache_references'] / 1e6:.2f}M" if r.get("cache_references") is not None else "n/a"
        cmiss = f"{r['cache_misses'] / 1e3:.1f}K" if r.get("cache_misses") is not None else "n/a"
        bmiss = f"{r['branch_misses'] / 1e3:.1f}K" if r.get("branch_misses") is not None else "n/a"
        lines.append(f"| `{r['label']}` | {ins} | {cyc} | **{ipc}** | {cref} | {cmiss} | {bmiss} |")
    return lines


def _find_row(rows: list[dict[str, Any]], label: str) -> dict[str, Any] | None:
    return next((r for r in rows if r.get("label") == label), None)


def _parse_alloc_summary(summary: str) -> dict[str, str]:
    m_all = re.search(r"allocs\s+(\S+)\s+bytes\s+(\S+)", summary)
    m_bc = re.search(r"buf-copies\s+(\S+)", summary)
    return {
        "allocs": m_all.group(1) if m_all else "n/a",
        "bytes": m_all.group(2) if m_all else "n/a",
        "buf_copies": m_bc.group(1) if m_bc else "n/a",
    }


def _count_scc_loop_traps(prof: dict[str, Any]) -> int:
    if "scc_blood_loop_traps" in prof:
        return int(prof["scc_blood_loop_traps"])
    total = 0
    for f in prof.get("top_findings", []):
        if "LoopTrap scc_blood." in f:
            m = re.search(r"count=(\d+)", f)
            total += int(m.group(1)) if m else 1
    return total


def compute_step3_vs_step4_deltas(step3: dict[str, Any], step4: dict[str, Any]) -> dict[str, Any]:
    wall_specs = [
        ("W1 `ref/scc` default", "w1_default_tabular", "scc-blood-native"),
        ("W1 `ref/scc` (`-j 4`)", "w1_default_tabular", "scc-blood-native (-j 4)"),
        ("W1 `ref/scc` (`--jobs 1`)", "w1_default_tabular", "scc-blood-native (--jobs 1)"),
        ("W1 `--no-complexity --no-cocomo`", "w1_no_cx_no_cocomo", "scc-blood-native"),
        ("W1 `--by-file --format json`", "w1_byfile_json", "scc-blood-native"),
        ("W2 `ref/scc/examples` (186 langs)", "w2_default_tabular", "scc-blood-native"),
        ("W3 `large_6k` default (all-core)", "w3_default_tabular", "scc-blood-native"),
        ("W3 `large_6k` (`-j 4`)", "w3_default_tabular", "scc-blood-native (-j 4)"),
        ("W3 `large_6k` (`--jobs 1`)", "w3_default_tabular", "scc-blood-native (--jobs 1)"),
        ("W3 `--no-complexity --no-cocomo`", "w3_no_cx_no_cocomo", "scc-blood-native"),
        ("W3 `--uloc --dryness`", "w3_uloc_dryness", "scc-blood-native"),
        ("W3 `--no-duplicates` (`-d`)", "w3_no_duplicates", "scc-blood-native"),
    ]
    wall_deltas: list[dict[str, Any]] = []
    for title, group, lbl in wall_specs:
        r3 = _find_row(step3["hyperfine"].get(group, []), lbl)
        r4 = _find_row(step4["hyperfine"].get(group, []), lbl)
        if r3 and r4:
            speedup_4_vs_3 = round(r3["mean_s"] / r4["mean_s"], 2) if r4["mean_s"] > 0 else 0.0
            wall_deltas.append(
                {
                    "workload": title,
                    "step3_ms": r3["mean_ms"],
                    "step3_vs_go": r3["speedup_vs_go"],
                    "step4_ms": r4["mean_ms"],
                    "step4_vs_go": r4["speedup_vs_go"],
                    "step4_vs_step3": speedup_4_vs_3,
                }
            )

    rss_specs = [
        ("W1 `ref/scc` default", "w1_default", "scc-blood-native", "scc-go"),
        ("W2 `ref/scc/examples` (186 langs)", "w2_default", "scc-blood-native", "scc-go"),
        ("W3 `large_6k` default", "w3_default", "scc-blood-native", "scc-go"),
        ("W3 `large_6k` (`--jobs 1` vs Go `1t`)", "w3_default", "scc-blood-native (--jobs 1)", "scc-go (1t)"),
        ("W3 `large_6k --uloc --dryness`", "w3_uloc_dryness", "scc-blood-native", "scc-go"),
        ("W3 `large_6k --no-duplicates`", "w3_no_duplicates", "scc-blood-native", "scc-go"),
    ]
    rss_deltas: list[dict[str, Any]] = []
    for title, group, lbl, go_lbl in rss_specs:
        r3 = _find_row(step3["time_v"].get(group, []), lbl)
        r4 = _find_row(step4["time_v"].get(group, []), lbl)
        go4 = _find_row(step4["time_v"].get(group, []), go_lbl)
        if r3 and r4:
            red = round(r3["max_rss_mib"] / r4["max_rss_mib"], 2) if r4["max_rss_mib"] > 0 else 0.0
            vs_go = round(go4["max_rss_mib"] / r4["max_rss_mib"], 2) if (go4 and r4["max_rss_mib"] > 0) else None
            rss_deltas.append(
                {
                    "workload": title,
                    "step3_mib": r3["max_rss_mib"],
                    "step4_mib": r4["max_rss_mib"],
                    "reduction_x": red,
                    "go_step4_mib": go4["max_rss_mib"] if go4 else None,
                    "less_than_go_x": vs_go,
                }
            )

    pmu_specs = [
        ("W1 `ref/scc` default", "w1_default_tabular", "scc-blood-native", "scc-go"),
        ("W2 `ref/scc/examples`", "w2_default_tabular", "scc-blood-native", "scc-go"),
        ("W3 `large_6k` default", "w3_default_tabular", "scc-blood-native", "scc-go"),
        ("W3 `large_6k` (`--jobs 1` vs Go `1t`)", "w3_default_tabular", "scc-blood-native (--jobs 1)", "scc-go (1t)"),
    ]
    pmu_deltas: list[dict[str, Any]] = []
    for title, group, lbl, go_lbl in pmu_specs:
        r3 = _find_row(step3["hyperfine"].get(group, []), lbl)
        r4 = _find_row(step4["hyperfine"].get(group, []), lbl)
        go4 = _find_row(step4["hyperfine"].get(group, []), go_lbl)
        if r3 and r4 and r3.get("instructions") and r4.get("instructions"):
            pmu_deltas.append(
                {
                    "workload": title,
                    "step3_insns": r3["instructions"],
                    "step4_insns": r4["instructions"],
                    "insns_reduction_x": round(r3["instructions"] / r4["instructions"], 2),
                    "go_step4_insns": go4["instructions"] if go4 else None,
                    "step3_cycles": r3["cpu_cycles"],
                    "step4_cycles": r4["cpu_cycles"],
                    "step3_ipc": r3["ipc"],
                    "step4_ipc": r4["ipc"],
                }
            )

    alloc_deltas: list[dict[str, Any]] = []
    for key, title in (
        ("W1_refscc", "W1 `ref/scc`"),
        ("W2_examples", "W2 `ref/scc/examples`"),
        ("W3_large_6k", "W3 `large_6k`"),
    ):
        p3 = step3["blood_profile_alloc"].get(key)
        p4 = step4["blood_profile_alloc"].get(key)
        if p3 and p4:
            a3 = _parse_alloc_summary(p3.get("alloc_summary", ""))
            a4 = _parse_alloc_summary(p4.get("alloc_summary", ""))
            alloc_deltas.append(
                {
                    "workload": title,
                    "step3_allocs": a3["allocs"],
                    "step3_bytes": a3["bytes"],
                    "step3_buf_copies": a3["buf_copies"],
                    "step3_loop_traps": _count_scc_loop_traps(p3),
                    "step4_allocs": a4["allocs"],
                    "step4_bytes": a4["bytes"],
                    "step4_buf_copies": a4["buf_copies"],
                    "step4_loop_traps": _count_scc_loop_traps(p4),
                }
            )

    bin_deltas: list[dict[str, Any]] = []
    for bname in ("scc-blood-generic", "scc-blood-native"):
        b3 = next((b for b in step3.get("binaries", []) if b["name"] == bname), None)
        b4 = next((b for b in step4.get("binaries", []) if b["name"] == bname), None)
        if b3 and b4:
            bin_deltas.append(
                {
                    "name": bname,
                    "step3_raw_mib": b3["raw_mib"],
                    "step3_raw_bytes": b3["raw_bytes"],
                    "step3_ymm": b3["ymm_insns"],
                    "step4_raw_mib": b4["raw_mib"],
                    "step4_raw_bytes": b4["raw_bytes"],
                    "step4_ymm": b4["ymm_insns"],
                }
            )

    return {
        "wall": wall_deltas,
        "rss": rss_deltas,
        "pmu": pmu_deltas,
        "allocs": alloc_deltas,
        "binaries": bin_deltas,
    }


def render_markdown(data: dict[str, Any]) -> str:
    env = data["environment"]
    tools = env["tools"]
    lg = data["large_corpus"]
    parity = data["parity_gate"]
    hf = data["hyperfine"]
    tv = data["time_v"]
    bins = data["binaries"]
    micro = data["blood_bench"]
    profs = data["blood_profile_alloc"]

    md: list[str] = []
    md.append("# Comparative Benchmark Results: Go `scc` vs Blood `scc-blood` vs Rust `tokei`\n")
    md.append(
        "> Generated sequentially inside `nix develop` with zero CPU contention, warm page cache, "
        "`hyperfine -N`, GNU `time -v` (median of 3), `blood bench --samples 10`, and `blood profile --alloc`.\n"
    )

    # 1. Environment
    md.append("## 1. Environment & Toolchain\n")
    md.append("| Property | Value |")
    md.append("|---|---|")
    md.append(f"| CPU | `{env['cpu_model']}` ({env['physical_cores']} cores / {env['logical_threads']} threads, `{env['arch']}`) |")
    md.append(f"| ISA Flags | `{', '.join(env['isa_flags'])}` |")
    md.append(f"| RAM | `{env['ram_gib']:.2f} GiB` |")
    md.append(f"| OS / Kernel | `{env['os_kernel']}` (`perf_event_paranoid={env['perf_event_paranoid']}`) |")
    md.append(f"| Go | `{tools['go']}` (`{tools['scc_go']}`) |")
    md.append(f"| Blood | `{tools['blood']}` (`{tools['scc_blood']}`) |")
    md.append(f"| Rust Reference | `{tools['tokei']}` |")
    md.append(f"| Harness Tools | `{tools['hyperfine']}`, `{tools['gnu_time']}`, `{tools['python']}` |")
    md.append(
        f"| Large Synthetic Corpus (`W3`) | `{lg['countable_files']:,}` countable files (`{lg['countable_mib']:.2f} MiB`, "
        f"`{lg['duplicate_files']}` exact duplicates) + `{lg['ignored_files']}` ignored files, seed `{lg['seed']}`, "
        f"manifest `{str(lg['manifest_sha256'])[:16]}` |"
    )
    md.append("")

    # 2. Parity Gate
    md.append("## 2. Mandatory Parity Gate\n")
    md.append("| Check | Result | Details |")
    md.append("|---|---|---|")
    md.append(f"| `bench/bin/scc-blood-generic` (68 baselines) | **PASS** | `{parity['scc-blood-generic']['baselines_68']}` |")
    md.append(f"| `bench/bin/scc-blood-native` parallel (68 baselines) | **PASS** | `{parity['scc-blood-native']['baselines_68']}` |")
    md.append(f"| `bench/bin/scc-blood-native --jobs 1` (68 baselines) | **PASS** | `{parity['scc-blood-native-1t']['baselines_68']}` |")
    for mode_key, mode_label in (
        ("default", "`large_6k` default (`scc-go` vs `scc-blood-native`)"),
        ("no_cx_no_cocomo", "`large_6k --no-complexity --no-cocomo` (`scc-go` vs `scc-blood-native`)"),
        ("uloc_dryness", "`large_6k --uloc --dryness` (`scc-go` vs `scc-blood-native`)"),
        ("no_duplicates", "`large_6k --no-duplicates` (`scc-go` vs `scc-blood-native`)"),
    ):
        if mode_key not in parity["large_6k"]:
            continue
        t = parity["large_6k"][mode_key]["totals"]
        md.append(
            f"| {mode_label} | **0-diff PASS** | "
            f"{t['languages']} langs, {t['files']:,} files, {t['lines']:,} lines, "
            f"{t['code']:,} code, {t['complexity']:,} cx, {t['bytes']:,} B |"
        )
    md.append("")

    # 2b. Step 3 (Initial Port) vs Step 4 (Optimized: Pass 4A + Pass 4B) Deltas
    deltas = data.get("step3_vs_step4_deltas")
    if deltas:
        md.append("## 2b. Step 3 (Initial Port) vs Step 4 (Optimized: Pass 4A + Pass 4B)\n")
        md.append(
            "> Baseline Step 3 numbers pinned in `bench/results_step3.json`; Step 4 incorporates Pass 4A "
            "(zero-alloc counter/walker, 0 `LoopTrap`s, 28B compact Trie, fused work-stealing walk+count, "
            "sharded BLAKE2b dedup) and Pass 4B (19 AVX2 SIMD fast language scanners + vectorized heuristics).\n"
        )

        md.append("### Wall-Clock Speedup Delta (`scc-blood-native`)\n")
        md.append("| Workload | Step 3 Blood (ms) | Step 3 vs `scc-go` | Step 4 Blood (ms) | Step 4 vs `scc-go` | Step 4 / Step 3 |")
        md.append("|---|---:|---:|---:|---:|---:|")
        for r in deltas["wall"]:
            md.append(
                f"| {r['workload']} | {r['step3_ms']:.2f} | {r['step3_vs_go']:.2f}× | "
                f"**{r['step4_ms']:.2f}** | **{r['step4_vs_go']:.2f}×** | **{r['step4_vs_step3']:.2f}×** |"
            )

        md.append("\n### Peak RAM Delta (GNU `time -v` Max RSS)\n")
        md.append("| Workload | Step 3 Blood (MiB) | Step 4 Blood (MiB) | Step 3 → 4 Reduction | Step 4 `scc-go` (MiB) | Blood vs Go RAM |")
        md.append("|---|---:|---:|---:|---:|---:|")
        for r in deltas["rss"]:
            go_str = f"{r['go_step4_mib']:.2f}" if r["go_step4_mib"] is not None else "n/a"
            vs_str = f"**{r['less_than_go_x']:.1f}× less**" if r["less_than_go_x"] is not None else "n/a"
            md.append(
                f"| {r['workload']} | {r['step3_mib']:.2f} | **{r['step4_mib']:.2f}** | "
                f"{r['reduction_x']:.2f}× | {go_str} | {vs_str} |"
            )

        md.append("\n### CPU PMU Instructions & Cycles Delta (`hyperfine 2.0.0`)\n")
        md.append("| Workload | Step 3 Insns | Step 4 Insns | Insns Reduction | Step 4 `scc-go` Insns | Step 3 → 4 Cycles | Step 3 → 4 IPC |")
        md.append("|---|---:|---:|---:|---:|---:|---:|")
        for r in deltas["pmu"]:
            go_i = f"{r['go_step4_insns'] / 1e6:.1f}M" if r["go_step4_insns"] is not None else "n/a"
            md.append(
                f"| {r['workload']} | {r['step3_insns'] / 1e6:.1f}M | **{r['step4_insns'] / 1e6:.1f}M** | "
                f"**{r['insns_reduction_x']:.2f}× fewer** | {go_i} | "
                f"{r['step3_cycles'] / 1e6:.1f}M → {r['step4_cycles'] / 1e6:.1f}M | "
                f"{r['step3_ipc']:.2f} → **{r['step4_ipc']:.2f}** |"
            )

        md.append("\n### Heap Allocations & Static `LoopTrap`s Delta (`blood profile --alloc`)\n")
        md.append("| Workload | Step 3 Allocs / Bytes / Copies | Step 4 Allocs / Bytes / Copies | `scc_blood` `LoopTrap`s |")
        md.append("|---|---:|---:|---:|")
        for r in deltas["allocs"]:
            md.append(
                f"| {r['workload']} | {r['step3_allocs']} / {r['step3_bytes']} / {r['step3_buf_copies']} | "
                f"**{r['step4_allocs']} / {r['step4_bytes']} / {r['step4_buf_copies']}** | "
                f"{r['step3_loop_traps']} → **{r['step4_loop_traps']}** |"
            )

        md.append("\n### Binary Size & AVX2 SIMD Delta\n")
        md.append("| Binary | Step 3 Size (`ymm`) | Step 4 Size (`ymm`) |")
        md.append("|---|---:|---:|")
        for r in deltas["binaries"]:
            md.append(
                f"| `{r['name']}` | {r['step3_raw_mib']:.3f} MiB ({r['step3_ymm']:,} `ymm`) | "
                f"**{r['step4_raw_mib']:.3f} MiB** (**{r['step4_ymm']:,} `ymm`**) |"
            )

        # Apples-to-apples 1T / 4T / Full-core thread scaling table on W3
        w3_hf = hf["w3_default_tabular"]
        w3_tv = tv["w3_default"]
        scaling_pairs = [
            ("1 thread (`GOMAXPROCS=1` vs `--jobs 1`)", "scc-go (1t)", "scc-blood-native (--jobs 1)"),
            ("4 threads (`GOMAXPROCS=4` vs `-j 4`)", "scc-go (4t)", "scc-blood-native (-j 4)"),
            ("All cores (default parallel)", "scc-go", "scc-blood-native"),
        ]
        md.append("\n### W3 (`large_6k`) Apples-to-Apples Thread Scaling: Go `scc` vs Blood `scc-blood-native`\n")
        md.append("| Concurrency | `scc-go` Wall (MiB/s) | `scc-blood-native` Wall (MiB/s) | Blood vs Go Speedup | `scc-go` RSS | Blood RSS |")
        md.append("|---|---:|---:|---:|---:|---:|")
        for tier, go_lbl, bl_lbl in scaling_pairs:
            gh = _find_row(w3_hf, go_lbl)
            bh = _find_row(w3_hf, bl_lbl)
            gt = _find_row(w3_tv, go_lbl)
            bt = _find_row(w3_tv, bl_lbl)
            if gh and bh:
                sp = gh["mean_s"] / bh["mean_s"] if bh["mean_s"] > 0 else 0.0
                grss = f"{gt['max_rss_mib']:.2f} MiB" if gt else "n/a"
                brss = f"**{bt['max_rss_mib']:.2f} MiB**" if bt else "n/a"
                md.append(
                    f"| {tier} | {gh['mean_ms']:.2f} ms ({gh.get('throughput_mib_s', 0.0):.0f}) | "
                    f"**{bh['mean_ms']:.2f} ms ({bh.get('throughput_mib_s', 0.0):.0f})** | "
                    f"**{sp:.2f}×** | {grss} | {brss} |"
                )
        md.append("")

    # 3. Wall Time (hyperfine -N)
    md.append("## 3. Wall-Clock Benchmarks (`hyperfine -N`, warm cache)\n")
    md.append("### W1 — `ref/scc` (224 files, 15 languages, real Go/JSON repo)\n")
    md.append("#### W1a: Default `tabular`\n")
    md.extend(fmt_hf_table(hf["w1_default_tabular"]))
    md.append("\n#### W1b: Apples-to-apples `--no-complexity --no-cocomo` vs `tokei`\n")
    md.extend(fmt_hf_table(hf["w1_no_cx_no_cocomo"]))
    md.append("\n#### W1c: `--by-file --format json`\n")
    md.extend(fmt_hf_table(hf["w1_byfile_json"]))

    md.append("\n### W2 — `ref/scc/examples` (273 files, 186 languages — lazy Trie compilation stress)\n")
    md.extend(fmt_hf_table(hf["w2_default_tabular"]))

    w3_lang_count = parity["large_6k"]["default"]["totals"]["languages"]
    md.append(f"\n### W3 — `large_6k` ({lg['countable_files']:,} files, {lg['countable_mib']:.2f} MiB, {w3_lang_count} languages)\n")
    md.append("#### W3a: Default `tabular` (including thread scaling)\n")
    md.extend(fmt_hf_table(hf["w3_default_tabular"], show_throughput=True))
    md.append("\n#### W3b: Apples-to-apples `--no-complexity --no-cocomo` vs `tokei`\n")
    md.extend(fmt_hf_table(hf["w3_no_cx_no_cocomo"], show_throughput=True))
    md.append("\n#### W3c: `--uloc --dryness`\n")
    md.extend(fmt_hf_table(hf["w3_uloc_dryness"], show_throughput=True))
    md.append("\n#### W3d: `--no-duplicates` (`-d`, BLAKE2b-256 deduplication)\n")
    md.extend(fmt_hf_table(hf["w3_no_duplicates"], show_throughput=True))
    md.append("")

    # 4. Peak RAM & CPU
    md.append("## 4. Peak RAM & CPU Utilization (GNU `time -v`, median of 3)\n")
    for key, title in (
        ("w1_default", "W1 — `ref/scc` (default)"),
        ("w2_default", "W2 — `ref/scc/examples` (default)"),
        ("w3_default", "W3 — `large_6k` (default)"),
        ("w3_uloc_dryness", "W3 — `large_6k --uloc --dryness`"),
        ("w3_no_duplicates", "W3 — `large_6k --no-duplicates` (`-d`)"),
    ):
        md.append(f"### {title}\n")
        md.extend(fmt_rss_table(tv[key]))
        md.append("")

    # 4b. Hardware PMU Counters (from hyperfine 2.0.0 across Go, Blood, and Rust tokei)
    md.append("## 4b. Hardware PMU Counters (`hyperfine 2.0.0` mean across runs)\n")
    for key, title in (
        ("w1_default_tabular", "W1 — `ref/scc` (default)"),
        ("w2_default_tabular", "W2 — `ref/scc/examples` (186 languages)"),
        ("w3_default_tabular", "W3 — `large_6k` (default)"),
        ("w3_no_cx_no_cocomo", "W3 — `large_6k` (`--no-complexity --no-cocomo` vs `tokei`)"),
        ("w3_uloc_dryness", "W3 — `large_6k` (`--uloc --dryness`)"),
        ("w3_no_duplicates", "W3 — `large_6k` (`--no-duplicates` / `-d`)"),
    ):
        md.append(f"### {title}\n")
        md.extend(fmt_hw_table(hf[key]))
        md.append("")

    # 5. Binary Sizes & ISA Vectorization
    md.append("## 5. Binary Sizes & SIMD (`objdump -d` AVX2 `ymm` / AVX-512 `zmm`)\n")
    md.append("| Binary | Raw Size | Stripped Size | AVX2 (`ymm`) insns | AVX-512 (`zmm`) insns | Build Time (s) |")
    md.append("|---|---:|---:|---:|---:|---:|")
    build_t = data["build_times_s"]
    for b in bins:
        st = f"{b['stripped_mib']:.3f} MiB ({b['stripped_bytes']:,} B)" if b["stripped_bytes"] is not None else "n/a"
        bt = f"{build_t[b['name']]:.2f}" if b["name"] in build_t else "prebuilt"
        md.append(
            f"| `{b['name']}` (`{b['path']}`) | {b['raw_mib']:.3f} MiB ({b['raw_bytes']:,} B) | {st} | "
            f"{b['ymm_insns']:,} | {b['zmm_insns']:,} | {bt} |"
        )
    md.append("")

    # 6. Blood Micro-benchmarks & HW PMU
    md.append("## 6. Blood Native Micro-Benchmarks (`blood bench --samples 10" + (" --hw" if micro["hw_counters_enabled"] else "") + "`)\n")
    md.append("```text")
    md.extend(micro["output_lines"])
    md.append("```\n")

    perf_info = data["perf_stat"]
    if perf_info.get("available"):
        md.append("### External `perf stat` HW Counters (W3 `large_6k`)\n")
        for lbl, txt in perf_info["w3_large_6k"].items():
            md.append(f"#### `{lbl}`\n```text\n{txt}\n```\n")
    else:
        md.append(
            f"> Note: External `perf stat` skipped ({perf_info.get('reason', 'unavailable')}); "
            "HW PMU counters (instructions, cycles, IPC, branch misses, L1d, dTLB) are captured via `blood profile` and `blood bench --hw`.\n"
        )

    # 7. Heap Allocations & PMU Profile (Step 4 Optimization Input)
    md.append("## 7. Heap Allocations & PMU Hotspots (`blood profile scc_blood.main --alloc`)\n")
    for key, title in (
        ("W1_refscc", "W1 — `ref/scc`"),
        ("W2_examples", "W2 — `ref/scc/examples`"),
        ("W3_large_6k", "W3 — `<large_6k>`"),
    ):
        p = profs[key]
        md.append(f"### {title}\n")
        md.append(f"- **Run**: `{p['run_line']}`")
        if p["pmu_line"]:
            md.append(f"- **PMU**: `{p['pmu_line']}`")
        if p["stalls_line"]:
            md.append(f"- **Stalls & Mem**: `{p['stalls_line']}`")
        if p["alloc_summary"]:
            md.append(f"- **Alloc Summary**: `{p['alloc_summary']}`")
        if p["retain_line"]:
            md.append(f"- **Retained at Exit**: `{p['retain_line']}`")
        if p["top_runtime_sites"]:
            md.append("\n**Top Runtime Allocation Sites:**\n```text")
            md.extend(p["top_runtime_sites"])
            md.append("```")
        if p["top_findings"]:
            md.append("\n**Top Static Findings:**\n```text")
            md.extend(p["top_findings"])
            md.append("```")
        md.append("")

    return "\n".join(md)


def assert_no_pii(text: str, label: str) -> None:
    forbidden = []
    home = os.environ.get("HOME", "")
    if home:
        forbidden.append(home)
    host = socket.gethostname()
    if host and len(host) >= 3:
        forbidden.append(host)
    try:
        user = getpass.getuser()
        if user and len(user) >= 3:
            forbidden.append(f"/{user}/")
    except Exception:
        pass
    for needle in forbidden:
        if needle in text:
            raise AssertionError(f"PII/host leak detected in {label}: found {needle!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Step 3 comparative benchmarks for scc-blood.")
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Skip rebuilding binaries if already present in bench/bin/.",
    )
    args = parser.parse_args()

    tokei_which = shutil.which("tokei")
    time_which = shutil.which("time")
    if not tokei_which or not time_which:
        print("ERROR: must run inside `nix develop` (tokei and GNU time required)", file=sys.stderr)
        return 2
    tokei_bin = Path(tokei_which)
    time_bin = Path(time_which)

    overall_t0 = time.monotonic()
    build_times: dict[str, float] = {}

    try:
        if not args.skip_build:
            build_times = build_targets()

        # Generate large_6k corpus
        print(f"Generating large_6k corpus into {LARGE_CORPUS_DIR}...")
        gen_proc = run_cmd(
            [sys.executable, str(BENCH_DIR / "gen_large_corpus.py"), "--out", str(LARGE_CORPUS_DIR), "--json"]
        )
        large_stats = json.loads(gen_proc.stdout)
        print(
            f"  ready: {large_stats['countable_files']:,} files ({large_stats['countable_mib']:.2f} MiB, "
            f"{large_stats['duplicate_files']} duplicates, {large_stats['ignored_files']} ignored)"
        )

        # Environment metadata
        env_info = collect_environment(tokei_bin, time_bin)

        # Mandatory parity gate
        parity_info = run_parity_gate(LARGE_CORPUS_DIR)

        # Warm page cache for large_6k
        run_cmd([str(SCC_GO), str(LARGE_CORPUS_DIR)])
        run_cmd([str(SCC_BLOOD_NATIVE), str(LARGE_CORPUS_DIR)])

        # 3. Hyperfine sequential benchmarks
        print("[3/7] Running sequential hyperfine -N wall-time benchmarks...")
        hf_results: dict[str, Any] = {}

        go = str(SCC_GO)
        bg = str(SCC_BLOOD_GENERIC)
        bn = str(SCC_BLOOD_NATIVE)
        tk = str(tokei_bin)
        w3 = str(LARGE_CORPUS_DIR)
        one_t = {"GOMAXPROCS": "1"}
        four_t = {"GOMAXPROCS": "4"}

        hf_results["w1_default_tabular"] = run_workload_group(
            "W1 default tabular (ref/scc)",
            [
                ("scc-go", f"{go} ref/scc", None),
                ("scc-go (1t)", f"{go} ref/scc", one_t),
                ("scc-blood-native", f"{bn} ref/scc", None),
                ("scc-blood-native (-j 4)", f"{bn} -j 4 ref/scc", None),
                ("scc-blood-native (--jobs 1)", f"{bn} --jobs 1 ref/scc", None),
                ("scc-blood-generic", f"{bg} ref/scc", None),
                ("tokei", f"{tk} ref/scc", None),
            ],
            warmup=5,
            min_runs=20,
        )

        hf_results["w1_no_cx_no_cocomo"] = run_workload_group(
            "W1 apples-to-apples --no-complexity --no-cocomo (ref/scc)",
            [
                ("scc-go", f"{go} --no-complexity --no-cocomo ref/scc", None),
                ("scc-blood-native", f"{bn} --no-complexity --no-cocomo ref/scc", None),
                ("tokei", f"{tk} ref/scc", None),
            ],
            warmup=5,
            min_runs=20,
        )

        hf_results["w1_byfile_json"] = run_workload_group(
            "W1 --by-file --format json (ref/scc)",
            [
                ("scc-go", f"{go} --by-file --format json ref/scc", None),
                ("scc-blood-native", f"{bn} --by-file --format json ref/scc", None),
                ("scc-blood-native (--jobs 1)", f"{bn} --jobs 1 --by-file --format json ref/scc", None),
            ],
            warmup=5,
            min_runs=20,
        )

        hf_results["w2_default_tabular"] = run_workload_group(
            "W2 default tabular (ref/scc/examples, 186 langs)",
            [
                ("scc-go", f"{go} ref/scc/examples", None),
                ("scc-go (1t)", f"{go} ref/scc/examples", one_t),
                ("scc-blood-native", f"{bn} ref/scc/examples", None),
                ("scc-blood-native (-j 4)", f"{bn} -j 4 ref/scc/examples", None),
                ("scc-blood-native (--jobs 1)", f"{bn} --jobs 1 ref/scc/examples", None),
                ("scc-blood-generic", f"{bg} ref/scc/examples", None),
                ("tokei", f"{tk} ref/scc/examples", None),
            ],
            warmup=5,
            min_runs=20,
        )

        w3_bytes = int(large_stats["countable_bytes"])

        hf_results["w3_default_tabular"] = run_workload_group(
            "W3 default tabular (large_6k, 6000 files)",
            [
                ("scc-go", f"{go} {w3}", None),
                ("scc-go (4t)", f"{go} {w3}", four_t),
                ("scc-go (1t)", f"{go} {w3}", one_t),
                ("scc-blood-native", f"{bn} {w3}", None),
                ("scc-blood-native (-j 4)", f"{bn} -j 4 {w3}", None),
                ("scc-blood-native (--jobs 1)", f"{bn} --jobs 1 {w3}", None),
                ("scc-blood-generic", f"{bg} {w3}", None),
                ("tokei", f"{tk} {w3}", None),
            ],
            warmup=3,
            min_runs=10,
            corpus_bytes=w3_bytes,
        )

        hf_results["w3_no_cx_no_cocomo"] = run_workload_group(
            "W3 apples-to-apples --no-complexity --no-cocomo (large_6k)",
            [
                ("scc-go", f"{go} --no-complexity --no-cocomo {w3}", None),
                ("scc-blood-native", f"{bn} --no-complexity --no-cocomo {w3}", None),
                ("tokei", f"{tk} {w3}", None),
            ],
            warmup=3,
            min_runs=10,
            corpus_bytes=w3_bytes,
        )

        hf_results["w3_uloc_dryness"] = run_workload_group(
            "W3 --uloc --dryness (large_6k)",
            [
                ("scc-go", f"{go} --uloc --dryness {w3}", None),
                ("scc-blood-native", f"{bn} --uloc --dryness {w3}", None),
            ],
            warmup=3,
            min_runs=10,
            corpus_bytes=w3_bytes,
        )

        hf_results["w3_no_duplicates"] = run_workload_group(
            "W3 --no-duplicates / -d (large_6k)",
            [
                ("scc-go", f"{go} --no-duplicates {w3}", None),
                ("scc-blood-native", f"{bn} --no-duplicates {w3}", None),
            ],
            warmup=3,
            min_runs=10,
            corpus_bytes=w3_bytes,
        )

        # 4. Peak RAM & CPU via GNU time -v
        print("[4/7] Measuring Peak RAM & CPU utilization (GNU time -v, median of 3)...")
        time_v_results: dict[str, list[dict[str, Any]]] = {}

        for key, target_path in (("w1_default", "ref/scc"), ("w2_default", "ref/scc/examples"), ("w3_default", w3)):
            print(f"  time -v group: {key}")
            entries_tv = [
                measure_time_v(time_bin, "scc-go", [go, target_path]),
            ]
            if key == "w3_default":
                entries_tv.append(measure_time_v(time_bin, "scc-go (4t)", [go, target_path], extra_env=four_t))
            entries_tv.extend(
                [
                    measure_time_v(time_bin, "scc-go (1t)", [go, target_path], extra_env=one_t),
                    measure_time_v(time_bin, "scc-blood-native", [bn, target_path]),
                    measure_time_v(time_bin, "scc-blood-native (-j 4)", [bn, "-j", "4", target_path]),
                    measure_time_v(time_bin, "scc-blood-native (--jobs 1)", [bn, "--jobs", "1", target_path]),
                    measure_time_v(time_bin, "scc-blood-generic", [bg, target_path]),
                    measure_time_v(time_bin, "tokei", [tk, target_path]),
                ]
            )
            time_v_results[key] = entries_tv

        print("  time -v group: w3_uloc_dryness")
        time_v_results["w3_uloc_dryness"] = [
            measure_time_v(time_bin, "scc-go", [go, "--uloc", "--dryness", w3]),
            measure_time_v(time_bin, "scc-blood-native", [bn, "--uloc", "--dryness", w3]),
            measure_time_v(time_bin, "scc-blood-native (--jobs 1)", [bn, "--jobs", "1", "--uloc", "--dryness", w3]),
        ]

        print("  time -v group: w3_no_duplicates")
        time_v_results["w3_no_duplicates"] = [
            measure_time_v(time_bin, "scc-go", [go, "--no-duplicates", w3]),
            measure_time_v(time_bin, "scc-blood-native", [bn, "--no-duplicates", w3]),
            measure_time_v(time_bin, "scc-blood-native (--jobs 1)", [bn, "--jobs", "1", "--no-duplicates", w3]),
        ]

        # 5. Blood micro-benchmarks & perf probe
        micro_info = run_blood_microbenches()
        perf_info = probe_perf_stat(LARGE_CORPUS_DIR, tokei_bin)

        # 6. Blood allocation & PMU profiles
        profile_info = run_blood_profiles(LARGE_CORPUS_DIR)

        # 7. Binary sizes & AVX2/AVX-512 disassembly inspection
        print("[7/7] Inspecting binary sizes (raw & stripped) and SIMD instruction counts...")
        binaries_info = [
            inspect_binary("scc-go", SCC_GO, "bench/bin/scc-go"),
            inspect_binary("scc-blood-generic", SCC_BLOOD_GENERIC, "bench/bin/scc-blood-generic"),
            inspect_binary("scc-blood-native", SCC_BLOOD_NATIVE, "bench/bin/scc-blood-native"),
            inspect_binary("tokei", tokei_bin, "tokei (nix devShell)"),
        ]
        for b in binaries_info:
            print(
                f"  {b['name']:<20} raw={b['raw_mib']:.3f} MiB  stripped={b['stripped_mib']} MiB  "
                f"ymm={b['ymm_insns']:,}  zmm={b['zmm_insns']:,}"
            )

        payload: dict[str, Any] = {
            "environment": env_info,
            "build_times_s": build_times,
            "large_corpus": large_stats,
            "parity_gate": parity_info,
            "hyperfine": hf_results,
            "time_v": time_v_results,
            "binaries": binaries_info,
            "blood_bench": micro_info,
            "perf_stat": perf_info,
            "blood_profile_alloc": profile_info,
            "total_suite_seconds": round(time.monotonic() - overall_t0, 2),
        }

        if RESULTS_STEP3_JSON.is_file():
            step3_data = json.loads(RESULTS_STEP3_JSON.read_text(encoding="utf-8"))
            payload["step3_vs_step4_deltas"] = compute_step3_vs_step4_deltas(step3_data, payload)

        json_text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        md_text = render_markdown(payload).rstrip("\n") + "\n"

        assert_no_pii(json_text, "bench/results.json")
        assert_no_pii(md_text, "bench/results.md")

        RESULTS_JSON.write_text(json_text, encoding="utf-8")
        RESULTS_MD.write_text(md_text, encoding="utf-8")
        print(f"\nWrote {RESULTS_JSON} and {RESULTS_MD} in {payload['total_suite_seconds']:.1f}s.")
        return 0
    finally:
        if LARGE_CORPUS_DIR.exists():
            shutil.rmtree(LARGE_CORPUS_DIR)
            print(f"Cleaned up {LARGE_CORPUS_DIR}")


if __name__ == "__main__":
    raise SystemExit(main())
