"""Before/after performance benchmarking for dependency migrations."""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def measure_command(command: str, cwd: Path, iterations: int = 5, warmup: int = 1) -> dict[str, Any]:
    """Measure wall-clock execution time of a shell command across iterations."""
    for _ in range(max(0, warmup)):
        subprocess.run(command, shell=True, cwd=str(cwd), capture_output=True, text=True)

    samples_ms: list[float] = []
    last_rc = 0
    for _ in range(max(1, iterations)):
        t0 = time.perf_counter()
        proc = subprocess.run(command, shell=True, cwd=str(cwd), capture_output=True, text=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        last_rc = proc.returncode
        samples_ms.append(round(elapsed_ms, 3))

    return _summarize_samples(samples_ms, command=command, returncode=last_rc)


def measure_python_import(module_name: str, iterations: int = 5) -> dict[str, Any]:
    """Measure Python import startup latency and peak memory using tracemalloc."""
    probe = (
        "import json, time, tracemalloc\n"
        "tracemalloc.start()\n"
        "t0 = time.perf_counter()\n"
        f"__import__({module_name!r})\n"
        "dt_ms = (time.perf_counter() - t0) * 1000.0\n"
        "_, peak = tracemalloc.get_traced_memory()\n"
        "tracemalloc.stop()\n"
        "print(json.dumps({'ms': round(dt_ms, 3), 'peak_kb': round(peak / 1024.0, 2)}))\n"
    )
    samples_ms: list[float] = []
    peaks_kb: list[float] = []
    for _ in range(max(1, iterations)):
        proc = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return {
                "module": module_name,
                "ok": False,
                "error": proc.stderr.strip() or f"Failed to import {module_name}",
            }
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        samples_ms.append(float(data["ms"]))
        peaks_kb.append(float(data["peak_kb"]))

    summary = _summarize_samples(samples_ms, command=f"import {module_name}", returncode=0)
    summary["module"] = module_name
    summary["ok"] = True
    summary["peak_memory_kb"] = round(statistics.median(peaks_kb), 2)
    return summary


def compare_benchmarks(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compute exact before/after deltas for latency and optional memory."""
    b_med = float(before.get("median_ms") or 0.0)
    a_med = float(after.get("median_ms") or 0.0)
    latency_delta_ms = round(a_med - b_med, 3)
    latency_delta_pct = round(((a_med - b_med) / b_med) * 100.0, 2) if b_med > 0 else 0.0

    mem_delta_pct = None
    if "peak_memory_kb" in before and "peak_memory_kb" in after:
        b_mem = float(before["peak_memory_kb"])
        a_mem = float(after["peak_memory_kb"])
        mem_delta_pct = round(((a_mem - b_mem) / b_mem) * 100.0, 2) if b_mem > 0 else 0.0

    verdict = (
        "Faster after the divorce. Clean upgrade."
        if latency_delta_pct < -2.0
        else (
            "Roughly tied on speed, with modern maintenance gained."
            if abs(latency_delta_pct) <= 2.0
            else "Slower after migration. Inspect hot paths before shipping."
        )
    )

    return {
        "before": before,
        "after": after,
        "delta": {
            "median_ms": latency_delta_ms,
            "median_pct": latency_delta_pct,
            "peak_memory_pct": mem_delta_pct,
        },
        "verdict": verdict,
    }


def _summarize_samples(samples_ms: list[float], command: str, returncode: int) -> dict[str, Any]:
    ordered = sorted(samples_ms)
    p95_idx = min(len(ordered) - 1, max(0, int(round(0.95 * (len(ordered) - 1)))))
    return {
        "command": command,
        "returncode": returncode,
        "iterations": len(samples_ms),
        "samples_ms": samples_ms,
        "min_ms": round(ordered[0], 3),
        "median_ms": round(statistics.median(ordered), 3),
        "mean_ms": round(statistics.mean(ordered), 3),
        "p95_ms": round(ordered[p95_idx], 3),
        "max_ms": round(ordered[-1], 3),
    }
