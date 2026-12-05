"""Command-line interface for Dependency Divorce (/divorce)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .benchmark import compare_benchmarks, measure_command, measure_python_import
from .catalog import COUNSELOR_OPENERS
from .codemods import (
    CODEMOD_REGISTRY,
    build_migration_plan,
    migrate_repository,
    supported_codemod_pairs,
)
from .hosts import HOST_TARGETS, install_host_adapter
from .researcher import research_package
from .scanner import audit_repository


def _load_config(config_path: str | None) -> dict[str, Any]:
    if not config_path:
        return {}
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _emit(payload: dict[str, Any], text_body: str, md_body: str, args: argparse.Namespace) -> None:
    fmt = args.format
    if fmt == "json":
        rendered = json.dumps(payload, indent=2) + "\n"
    elif fmt == "markdown":
        rendered = md_body.rstrip() + "\n"
    else:
        rendered = text_body.rstrip() + "\n"

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        if args.verbose:
            sys.stderr.write(f"[divorce] Saved report to {out_path}\n")
    else:
        sys.stdout.write(rendered)


def _format_audit_text(data: dict[str, Any]) -> str:
    lines = [
        "=== DEPENDENCY DIVORCE :: RELATIONSHIP AUDIT ===",
        COUNSELOR_OPENERS[0],
        f"Repo: {data['repo']}",
        f"Scanned: {data['total_dependencies']} dependencies | Flagged: {data['flagged_count']} | Codemod-ready: {data['codemod_ready_count']}",
        "",
    ]
    if not data["findings"]:
        lines.append("No manifests or flagged imports found. Either this repo is spotless or it's hiding its secrets.")
        return "\n".join(lines)

    for item in data["findings"]:
        tag = "[CODEMOD]" if item["codemod_available"] else "[GUIDED]"
        alts = ", ".join(item["alternatives"]) if item["alternatives"] else "manual review"
        lines.append(
            f"- {item['name']} ({item['ecosystem']} {item['spec']}) | Risk {item['risk_score']}/100 | {item['verdict']} {tag}"
        )
        lines.append(f"  Verdict: {item['counselor_note']}")
        lines.append(f"  Evidence: {'; '.join(item['reasons'])}")
        lines.append(f"  Custody sites: {item['usage_count']} | Better matches: {alts}")
    return "\n".join(lines)


def _format_audit_md(data: dict[str, Any]) -> str:
    lines = [
        "# Dependency Divorce Audit Report",
        "",
        f"- **Repository**: `{data['repo']}`",
        f"- **Dependencies scanned**: {data['total_dependencies']}",
        f"- **Flagged for breakup**: {data['flagged_count']}",
        f"- **Codemod-ready**: {data['codemod_ready_count']}",
        "",
        "| Package | Ecosystem | Risk | Verdict | Usage Sites | Recommended Alternatives |",
        "| --- | --- | ---: | --- | ---: | --- |",
    ]
    for item in data["findings"]:
        alts = ", ".join(f"`{a}`" for a in item["alternatives"]) or "Manual review"
        lines.append(
            f"| `{item['name']}` | {item['ecosystem']} | {item['risk_score']}/100 | {item['verdict']} | {item['usage_count']} | {alts} |"
        )
    return "\n".join(lines)


def _format_research_text(data: dict[str, Any]) -> str:
    lines = [
        f"=== DEPENDENCY DIVORCE :: MATCHMAKER ({data['package']}) ===",
        COUNSELOR_OPENERS[1],
        f"Ecosystem: {data['ecosystem']} | Status: {data['status']}",
        f"Why leave: {data['reason']}",
        "",
        "Recommended rebounds:",
    ]
    if not data["alternatives"]:
        lines.append("  No curated replacement listed yet. Check registry downloads and recent commits.")
    for alt in data["alternatives"]:
        stdlib = " (stdlib, zero extra installs)" if alt.get("stdlib") else ""
        lines.append(f"- {alt['name']}{stdlib} [{alt.get('difficulty', 'guided')}]")
        lines.append(f"  Why: {alt.get('why', '')}")
        if alt.get("live_health"):
            lh = alt["live_health"]
            lines.append(f"  Live registry: v{lh.get('latest_version')} (license: {lh.get('license')})")
    if data["api_mapping"]:
        lines.append("")
        lines.append("API translation cheatsheet:")
        for row in data["api_mapping"]:
            lines.append(f"  {row['before']}  ->  {row['after']}")
    return "\n".join(lines)


def _format_research_md(data: dict[str, Any]) -> str:
    lines = [
        f"# Replacement Research: `{data['package']}`",
        "",
        f"- **Ecosystem**: {data['ecosystem']}",
        f"- **Status**: {data['status']}",
        f"- **Reason**: {data['reason']}",
        "",
        "## Recommended Alternatives",
        "",
    ]
    for alt in data["alternatives"]:
        lines.append(f"- **`{alt['name']}`** ({alt.get('difficulty', 'guided')}): {alt.get('why', '')}")
    if data["api_mapping"]:
        lines.extend(["", "## API Mapping", "", "| Before | After |", "| --- | --- |"])
        for row in data["api_mapping"]:
            lines.append(f"| `{row['before']}` | `{row['after']}` |")
    return "\n".join(lines)


def _format_plan_text(data: dict[str, Any]) -> str:
    lines = [
        f"=== DEPENDENCY DIVORCE :: SETTLEMENT PLAN ({data['from']} -> {data['to']}) ===",
        COUNSELOR_OPENERS[2],
        f"Codemod available: {'Yes' if data['codemod_available'] else 'No (guided refactor)'}",
        f"Summary: {data['codemod_summary']}",
        f"Affected files ({len(data['affected_files'])}): {', '.join(data['affected_files']) or 'None detected'}",
        f"Detected test runner: {data['test_command'] or 'None detected'}",
        "",
        "Prenup checklist:",
    ]
    lines.extend(f"  {step}" for step in data["prenup_steps"])
    return "\n".join(lines)


def _format_plan_md(data: dict[str, Any]) -> str:
    lines = [
        f"# Divorce Settlement Plan: `{data['from']}` -> `{data['to']}`",
        "",
        f"- **Codemod available**: {'Yes' if data['codemod_available'] else 'No'}",
        f"- **Affected files**: {len(data['affected_files'])}",
        f"- **Test command**: `{data['test_command'] or 'none'}`",
        "",
        "## Prenup Steps",
        "",
    ]
    lines.extend(f"- {step}" for step in data["prenup_steps"])
    return "\n".join(lines)


def _format_migrate_text(data: dict[str, Any]) -> str:
    if not data.get("ok"):
        lines = [
            "=== DEPENDENCY DIVORCE :: MIGRATION HALTED ===",
            data.get("error") or "Post-migration tests failed.",
        ]
        if data.get("rolled_back"):
            lines.append("Prenup triggered: all edited files were rolled back cleanly.")
        if data.get("post_tests") and data["post_tests"].get("stderr"):
            lines.append(data["post_tests"]["stderr"].strip())
        return "\n".join(lines)

    mode = "DRY RUN (no files touched)" if data.get("dry_run") else "APPLIED & VERIFIED"
    lines = [
        f"=== DEPENDENCY DIVORCE :: {mode} ===",
        f"Breakup: {data['from']} -> {data['to']} | Files changed: {data['files_changed']}",
    ]
    if data.get("post_tests"):
        status = "PASS" if data["post_tests"]["passed"] else "FAIL"
        lines.append(f"Post-migration tests: {status} ({data['post_tests']['command']})")
    for patch in data.get("patches", []):
        lines.append("")
        lines.append(patch["diff"].rstrip())
    return "\n".join(lines)


def _format_migrate_md(data: dict[str, Any]) -> str:
    lines = [
        f"# Divorce Decree: `{data.get('from', '')}` -> `{data.get('to', '')}`",
        "",
        f"- **Status**: {'Passed' if data.get('ok') else 'Halted'}",
        f"- **Dry run**: {data.get('dry_run', False)}",
        f"- **Files changed**: {data.get('files_changed', 0)}",
        f"- **Rolled back**: {data.get('rolled_back', False)}",
    ]
    for patch in data.get("patches", []):
        lines.extend(["", f"### `{patch['file']}`", "", "```diff", patch["diff"].rstrip(), "```"])
    return "\n".join(lines)


def _format_bench_text(data: dict[str, Any]) -> str:
    b = data["before"]
    a = data["after"]
    d = data["delta"]
    lines = [
        "=== DEPENDENCY DIVORCE :: BEFORE VS AFTER BENCHMARK ===",
        f"Before: {b['command']} -> median {b['median_ms']} ms (p95 {b['p95_ms']} ms)",
        f"After:  {a['command']} -> median {a['median_ms']} ms (p95 {a['p95_ms']} ms)",
        f"Delta:  {d['median_ms']:+.3f} ms ({d['median_pct']:+.2f}%)",
    ]
    if d.get("peak_memory_pct") is not None:
        lines.append(
            f"Memory: {b['peak_memory_kb']} KB -> {a['peak_memory_kb']} KB ({d['peak_memory_pct']:+.2f}%)"
        )
    lines.append(f"Verdict: {data['verdict']}")
    return "\n".join(lines)


def _format_bench_md(data: dict[str, Any]) -> str:
    b = data["before"]
    a = data["after"]
    d = data["delta"]
    lines = [
        "# Performance Benchmark: Before vs After",
        "",
        "| Metric | Before | After | Delta |",
        "| --- | ---: | ---: | ---: |",
        f"| Median latency (ms) | {b['median_ms']} | {a['median_ms']} | {d['median_pct']:+.2f}% |",
        f"| P95 latency (ms) | {b['p95_ms']} | {a['p95_ms']} | {round(a['p95_ms'] - b['p95_ms'], 3):+.3f} ms |",
    ]
    if d.get("peak_memory_pct") is not None:
        lines.append(
            f"| Peak traced memory (KB) | {b['peak_memory_kb']} | {a['peak_memory_kb']} | {d['peak_memory_pct']:+.2f}% |"
        )
    lines.extend(["", f"**Verdict**: {data['verdict']}"])
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="divorce",
        description="Dependency Divorce: find abandoned libraries, research better replacements, migrate safely, and benchmark before vs after.",
    )
    parser.add_argument("--version", action="version", version=f"dependency-divorce {__version__}")

    # Common options parent
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="Optional JSON config file with defaults.")
    common.add_argument("--output", help="Write report output to a file path.")
    common.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Output format (default: text).",
    )
    common.add_argument("--verbose", action="store_true", help="Print diagnostic details to stderr.")

    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", parents=[common], help="Scan a repo for outdated and abandoned dependencies.")
    p_audit.add_argument("repo", nargs="?", default=".", help="Path to target repository.")
    p_audit.add_argument("--offline", action="store_true", help="Skip live PyPI/npm network queries.")

    p_res = sub.add_parser("research", parents=[common], help="Research modern alternatives for a package.")
    p_res.add_argument("package", help="Package name to research (for example: pytz, moment, requests).")
    p_res.add_argument("--ecosystem", choices=("auto", "python", "javascript"), default="auto")
    p_res.add_argument("--offline", action="store_true", help="Skip live registry lookups.")

    p_plan = sub.add_parser("plan", parents=[common], help="Build a divorce settlement plan for a migration pair.")
    p_plan.add_argument("repo", nargs="?", default=".", help="Path to target repository.")
    p_plan.add_argument("--from", dest="old_pkg", required=True, help="Dependency to leave behind.")
    p_plan.add_argument("--to", dest="new_pkg", required=True, help="Replacement dependency.")

    p_mig = sub.add_parser("migrate", parents=[common], help="Apply deterministic codemod with test verification and rollback.")
    p_mig.add_argument("repo", nargs="?", default=".", help="Path to target repository.")
    p_mig.add_argument("--from", dest="old_pkg", required=True, help="Dependency to leave behind.")
    p_mig.add_argument("--to", dest="new_pkg", required=True, help="Replacement dependency.")
    p_mig.add_argument("--dry-run", action="store_true", help="Preview unified diff without editing files.")
    p_mig.add_argument("--skip-tests", action="store_true", help="Skip baseline and post-migration test runs.")
    p_mig.add_argument("--no-rollback", action="store_true", help="Keep edits even if post-migration tests fail.")

    p_bench = sub.add_parser("bench", parents=[common], help="Measure performance before and after migration.")
    p_bench.add_argument("repo", nargs="?", default=".", help="Working directory for commands.")
    p_bench.add_argument("--before", help="Shell command representing pre-migration code.")
    p_bench.add_argument("--after", help="Shell command representing post-migration code.")
    p_bench.add_argument("--import-before", help="Python module name to benchmark import speed/memory before.")
    p_bench.add_argument("--import-after", help="Python module name to benchmark import speed/memory after.")
    p_bench.add_argument("--iterations", type=int, default=5, help="Measured iterations (default: 5).")

    p_cod = sub.add_parser("codemods", parents=[common], help="List all built-in deterministic codemod pairs.")

    p_host = sub.add_parser("install-host", parents=[common], help="Install the portable skill into a host workspace.")
    p_host.add_argument("host", choices=tuple(sorted(HOST_TARGETS)), help="Target agent host.")
    p_host.add_argument("--workspace", required=True, help="Target workspace directory.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = _load_config(getattr(args, "config", None))
    catalog_path = Path(cfg["catalog_path"]) if cfg.get("catalog_path") else None

    if args.command == "audit":
        offline = args.offline or bool(cfg.get("offline", False))
        data = audit_repository(
            Path(args.repo),
            offline=offline,
            catalog_path=catalog_path,
            supported_codemods=supported_codemod_pairs(),
        )
        _emit(data, _format_audit_text(data), _format_audit_md(data), args)
        return 0

    if args.command == "research":
        offline = args.offline or bool(cfg.get("offline", False))
        data = research_package(
            args.package,
            ecosystem=args.ecosystem,
            offline=offline,
            catalog_path=catalog_path,
        )
        _emit(data, _format_research_text(data), _format_research_md(data), args)
        return 0

    if args.command == "plan":
        data = build_migration_plan(Path(args.repo), args.old_pkg, args.new_pkg)
        _emit(data, _format_plan_text(data), _format_plan_md(data), args)
        return 0

    if args.command == "migrate":
        data = migrate_repository(
            Path(args.repo),
            args.old_pkg,
            args.new_pkg,
            dry_run=args.dry_run,
            skip_tests=args.skip_tests,
            rollback_on_failure=not args.no_rollback,
        )
        _emit(data, _format_migrate_text(data), _format_migrate_md(data), args)
        return 0 if data.get("ok") else 1

    if args.command == "bench":
        iters = int(cfg.get("iterations", args.iterations))
        if args.import_before and args.import_after:
            before = measure_python_import(args.import_before, iterations=iters)
            after = measure_python_import(args.import_after, iterations=iters)
            if not before.get("ok") or not after.get("ok"):
                err = before.get("error") or after.get("error") or "Import benchmark failed."
                sys.stderr.write(f"[divorce] Error: {err}\n")
                return 1
        elif args.before and args.after:
            before = measure_command(args.before, Path(args.repo), iterations=iters)
            after = measure_command(args.after, Path(args.repo), iterations=iters)
        else:
            sys.stderr.write(
                "[divorce] Error: provide either (--before and --after) or (--import-before and --import-after).\n"
            )
            return 2

        data = compare_benchmarks(before, after)
        _emit(data, _format_bench_text(data), _format_bench_md(data), args)
        return 0

    if args.command == "codemods":
        rows = [
            {"from": a, "to": b, "ecosystem": spec["ecosystem"], "summary": spec["summary"]}
            for (a, b), spec in sorted(CODEMOD_REGISTRY.items())
        ]
        payload = {"count": len(rows), "codemods": rows}
        text_lines = ["=== BUILT-IN DETERMINISTIC CODEMODS ==="] + [
            f"- {r['from']} -> {r['to']} ({r['ecosystem']}): {r['summary']}" for r in rows
        ]
        md_lines = [
            "# Built-in Codemods",
            "",
            "| From | To | Ecosystem | Summary |",
            "| --- | --- | --- | --- |",
        ] + [f"| `{r['from']}` | `{r['to']}` | {r['ecosystem']} | {r['summary']} |" for r in rows]
        _emit(payload, "\n".join(text_lines), "\n".join(md_lines), args)
        return 0

    if args.command == "install-host":
        data = install_host_adapter(args.host, Path(args.workspace))
        text = (
            f"Installed Dependency Divorce for {data['host']} at {data['installed_to']}.\n"
            f"Invoke it with: {data['command']}"
        )
        md = f"Installed `{data['host']}` skill at `{data['installed_to']}`. Invoke with `{data['command']}`."
        _emit(data, text, md, args)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
