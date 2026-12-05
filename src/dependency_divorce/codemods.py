"""Deterministic codemods, migration planning, unified diffs, and rollback safety."""

from __future__ import annotations

import difflib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .scanner import IGNORED_DIRS, normalize_pkg, scan_source_imports


@dataclass
class FilePatch:
    rel_path: str
    original: str
    updated: str
    diff: str


CodemodFn = Callable[[str, Path], str]


def _codemod_simplejson_to_json(text: str, _path: Path) -> str:
    text = re.sub(r"\bimport\s+simplejson\s+as\s+json\b", "import json", text)
    text = re.sub(r"\bimport\s+simplejson\b", "import json", text)
    text = re.sub(r"\bfrom\s+simplejson\s+import\b", "from json import", text)
    text = re.sub(r"\bsimplejson\.", "json.", text)
    return text


def _codemod_mock_to_unittest_mock(text: str, _path: Path) -> str:
    text = re.sub(r"\bfrom\s+mock\s+import\b", "from unittest.mock import", text)
    text = re.sub(r"\bimport\s+mock\b", "from unittest import mock", text)
    return text


def _replace_localize_calls(text: str) -> str:
    """Replace `<tz>.localize(<expr>)` with `<expr>.replace(tzinfo=<tz>)` handling nested parens."""
    pattern = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\.localize\(")
    out: list[str] = []
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            out.append(text[pos:])
            break
        out.append(text[pos : match.start()])
        tz_var = match.group(1)
        idx = match.end()
        depth = 1
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            idx += 1
        if depth == 0:
            inner = text[match.end() : idx - 1].strip()
            out.append(f"{inner}.replace(tzinfo={tz_var})")
            pos = idx
        else:
            out.append(text[match.start() : match.end()])
            pos = match.end()
    return "".join(out)


def _codemod_pytz_to_zoneinfo(text: str, _path: Path) -> str:
    if "pytz" not in text:
        return text
    text = re.sub(r"^\s*import\s+pytz\s*$", "from zoneinfo import ZoneInfo", text, flags=re.MULTILINE)
    text = re.sub(r"\bfrom\s+pytz\s+import\s+timezone\b", "from zoneinfo import ZoneInfo", text)
    text = re.sub(r"\bpytz\.timezone\s*\(", "ZoneInfo(", text)
    text = re.sub(r"\bpytz\.UTC\b", 'ZoneInfo("UTC")', text)
    text = re.sub(r"\bpytz\.utc\b", 'ZoneInfo("UTC")', text)
    text = _replace_localize_calls(text)
    return text


def _codemod_requests_to_httpx(text: str, _path: Path) -> str:
    if "requests" not in text:
        return text
    text = re.sub(r"^\s*import\s+requests\s*$", "import httpx", text, flags=re.MULTILINE)
    text = re.sub(r"\bfrom\s+requests\.exceptions\s+import\s+RequestException\b", "from httpx import HTTPError as RequestException", text)
    text = re.sub(r"\brequests\.exceptions\.RequestException\b", "httpx.HTTPError", text)
    text = re.sub(r"\brequests\.exceptions\.Timeout\b", "httpx.TimeoutException", text)
    text = re.sub(r"\brequests\.Session\s*\(", "httpx.Client(", text)
    text = re.sub(r"\brequests\.(get|post|put|delete|patch|head|options|request)\s*\(", r"httpx.\1(", text)
    return text


def _codemod_toml_to_tomllib(text: str, _path: Path) -> str:
    if "toml" not in text:
        return text
    if "toml.dump" in text or "toml.dumps" in text:
        # tomllib is read-only; do not break write callers
        return text
    text = re.sub(r"^\s*import\s+toml\s*$", "import tomllib", text, flags=re.MULTILINE)
    text = re.sub(r"\bfrom\s+toml\s+import\s+loads\b", "from tomllib import loads", text)
    text = re.sub(r"\btoml\.loads\s*\(", "tomllib.loads(", text)
    return text


def _codemod_optparse_to_argparse(text: str, _path: Path) -> str:
    if "optparse" not in text:
        return text
    text = re.sub(r"^\s*import\s+optparse\s*$", "import argparse", text, flags=re.MULTILINE)
    text = re.sub(r"\bfrom\s+optparse\s+import\s+OptionParser\b", "from argparse import ArgumentParser", text)
    text = re.sub(r"\boptparse\.OptionParser\s*\(", "argparse.ArgumentParser(", text)
    text = re.sub(r"\bOptionParser\s*\(", "ArgumentParser(", text)
    text = re.sub(r"\.add_option\s*\(", ".add_argument(", text)
    return text


def _codemod_pkg_resources_to_importlib_metadata(text: str, _path: Path) -> str:
    if "pkg_resources" not in text:
        return text
    text = re.sub(
        r"^\s*import\s+pkg_resources\s*$",
        "from importlib import metadata as importlib_metadata",
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"\bpkg_resources\.get_distribution\(\s*([^)]+?)\s*\)\.version\b",
        r"importlib_metadata.version(\1)",
        text,
    )
    return text


def _codemod_moment_to_dayjs(text: str, _path: Path) -> str:
    if "moment" not in text:
        return text
    text = re.sub(r"""import\s+moment\s+from\s+['"]moment['"]""", "import dayjs from 'dayjs'", text)
    text = re.sub(r"""const\s+moment\s*=\s*require\(\s*['"]moment['"]\s*\)""", "const dayjs = require('dayjs')", text)
    text = re.sub(r"\bmoment\s*\(", "dayjs(", text)
    return text


def _codemod_node_fetch_to_fetch(text: str, _path: Path) -> str:
    if "node-fetch" not in text:
        return text
    text = re.sub(r"""^\s*import\s+fetch\s+from\s+['"]node-fetch['"];?\s*\n?""", "", text, flags=re.MULTILINE)
    text = re.sub(r"""^\s*const\s+fetch\s*=\s*require\(\s*['"]node-fetch['"]\s*\);?\s*\n?""", "", text, flags=re.MULTILINE)
    return text


CODEMOD_REGISTRY: dict[tuple[str, str], dict[str, Any]] = {
    ("simplejson", "json"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_simplejson_to_json,
        "summary": "Replace simplejson imports and calls with Python stdlib json.",
    },
    ("mock", "unittest.mock"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_mock_to_unittest_mock,
        "summary": "Replace third-party mock backport with stdlib unittest.mock.",
    },
    ("pytz", "zoneinfo"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_pytz_to_zoneinfo,
        "summary": "Replace pytz.timezone, pytz.UTC, and .localize() with stdlib zoneinfo.ZoneInfo.",
    },
    ("requests", "httpx"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": False,
        "transform": _codemod_requests_to_httpx,
        "summary": "Replace requests HTTP calls, Session, and exceptions with httpx equivalents.",
    },
    ("toml", "tomllib"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_toml_to_tomllib,
        "summary": "Replace read-only toml.loads usage with Python 3.11+ stdlib tomllib.",
    },
    ("optparse", "argparse"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_optparse_to_argparse,
        "summary": "Replace OptionParser and add_option calls with argparse.ArgumentParser.",
    },
    ("pkg-resources", "importlib.metadata"): {
        "ecosystem": "python",
        "extensions": {".py"},
        "stdlib_target": True,
        "transform": _codemod_pkg_resources_to_importlib_metadata,
        "summary": "Replace pkg_resources.get_distribution().version with importlib.metadata.version().",
    },
    ("moment", "dayjs"): {
        "ecosystem": "javascript",
        "extensions": {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"},
        "stdlib_target": False,
        "transform": _codemod_moment_to_dayjs,
        "summary": "Replace moment imports and calls with dayjs.",
    },
    ("node-fetch", "fetch"): {
        "ecosystem": "javascript",
        "extensions": {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"},
        "stdlib_target": True,
        "transform": _codemod_node_fetch_to_fetch,
        "summary": "Remove node-fetch imports to use native Node 18+ global fetch.",
    },
}


def supported_codemod_pairs() -> set[tuple[str, str]]:
    return set(CODEMOD_REGISTRY.keys())


def resolve_codemod(old_pkg: str, new_pkg: str) -> tuple[tuple[str, str], dict[str, Any]] | None:
    o_low = old_pkg.strip().lower()
    n_low = new_pkg.strip().lower()
    for key, spec in CODEMOD_REGISTRY.items():
        eco = spec["ecosystem"]
        if (key[0] == o_low or key[0] == normalize_pkg(o_low, eco)) and (
            key[1] == n_low or key[1] == normalize_pkg(n_low, eco)
        ):
            return key, spec
    return None


def detect_test_command(repo: Path) -> list[str] | None:
    """Detect the project's test runner command."""
    if (repo / "package.json").exists():
        try:
            pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
            scripts = pkg.get("scripts") or {}
            if "test" in scripts and "no test specified" not in str(scripts["test"]).lower():
                return ["npm", "test"]
        except json.JSONDecodeError:
            pass

    if (repo / "go.mod").exists():
        return ["go", "test", "./..."]

    has_py_tests = any(
        p.name.startswith("test_") and p.suffix == ".py"
        for p in repo.rglob("*.py")
        if not any(part in IGNORED_DIRS for part in p.relative_to(repo).parts)
    )
    if has_py_tests:
        return [sys.executable, "-m", "unittest", "discover", "-s", str(repo), "-p", "test_*.py"]
    return None


def run_tests(repo: Path, test_cmd: list[str] | None = None) -> dict[str, Any]:
    """Execute the detected or custom test command and capture results."""
    cmd = test_cmd or detect_test_command(repo)
    if not cmd:
        return {
            "executed": False,
            "passed": True,
            "command": None,
            "returncode": 0,
            "stdout": "",
            "stderr": "No automated test suite detected.",
        }
    proc = subprocess.run(
        cmd,
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=120,
    )
    return {
        "executed": True,
        "passed": proc.returncode == 0,
        "command": " ".join(cmd),
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def build_migration_plan(repo: Path, old_pkg: str, new_pkg: str) -> dict[str, Any]:
    """Create a structured divorce settlement plan before touching code."""
    repo = repo.resolve()
    resolved = resolve_codemod(old_pkg, new_pkg)
    usage = scan_source_imports(repo)
    keys = {old_pkg.lower(), old_pkg.lower().replace("-", "_"), old_pkg.lower().replace("_", "-")}
    affected_sites = []
    for k in keys:
        for site in usage.get(k, []):
            affected_sites.append(
                {
                    "file": site.file,
                    "line": site.line,
                    "statement": site.statement,
                    "symbols": site.symbols,
                }
            )
    test_cmd = detect_test_command(repo)
    return {
        "repo": str(repo),
        "from": old_pkg,
        "to": new_pkg,
        "codemod_available": resolved is not None,
        "codemod_summary": resolved[1]["summary"] if resolved else "No deterministic codemod; use guided agent refactor.",
        "affected_files": sorted({s["file"] for s in affected_sites}),
        "usage_sites": affected_sites,
        "test_command": " ".join(test_cmd) if test_cmd else None,
        "prenup_steps": [
            "1. Run baseline test suite to confirm green status before migration.",
            "2. Capture pre-migration performance benchmark (latency, memory, import time).",
            "3. Preview unified diff with --dry-run.",
            "4. Apply codemod + manifest update with automatic .divorce-backup snapshot.",
            "5. Re-run tests; roll back automatically if any test fails.",
            "6. Capture post-migration benchmark and publish the Divorce Decree.",
        ],
    }


def _update_manifest_text(
    path: Path, text: str, old_pkg: str, new_pkg: str, stdlib_target: bool
) -> str:
    if path.name.startswith("requirements") and path.suffix == ".txt":
        new_lines = []
        pattern = re.compile(rf"^\s*{re.escape(old_pkg)}\b.*$", re.IGNORECASE)
        for line in text.splitlines():
            if pattern.match(line):
                if not stdlib_target:
                    new_lines.append(new_pkg)
            else:
                new_lines.append(line)
        return "\n".join(new_lines) + ("\n" if text.endswith("\n") else "")

    if path.name == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return text
        changed = False
        for sec in ("dependencies", "devDependencies"):
            block = data.get(sec)
            if isinstance(block, dict) and old_pkg in block:
                del block[old_pkg]
                if not stdlib_target:
                    block[new_pkg] = "latest"
                changed = True
        if changed:
            return json.dumps(data, indent=2) + "\n"
    return text


def migrate_repository(
    repo: Path,
    old_pkg: str,
    new_pkg: str,
    dry_run: bool = False,
    skip_tests: bool = False,
    rollback_on_failure: bool = True,
    test_cmd: list[str] | None = None,
) -> dict[str, Any]:
    """Apply a deterministic migration with baseline tests, backup, and rollback."""
    repo = repo.resolve()
    resolved = resolve_codemod(old_pkg, new_pkg)
    if resolved is None:
        return {
            "ok": False,
            "error": f"No built-in codemod for '{old_pkg}' -> '{new_pkg}'. Supported pairs: "
            + ", ".join(f"{a}->{b}" for a, b in sorted(CODEMOD_REGISTRY)),
            "patches": [],
        }

    (_, _), spec = resolved
    baseline_tests = None
    if not skip_tests and not dry_run:
        baseline_tests = run_tests(repo, test_cmd)
        if not baseline_tests["passed"]:
            return {
                "ok": False,
                "error": "Baseline tests failed before migration. Fix existing tests or pass --skip-tests.",
                "baseline_tests": baseline_tests,
                "patches": [],
            }

    patches: list[FilePatch] = []
    transform: CodemodFn = spec["transform"]
    exts: set[str] = spec["extensions"]
    stdlib_target: bool = spec["stdlib_target"]

    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(repo).parts
        if any(part in IGNORED_DIRS for part in rel_parts):
            continue
        rel = str(path.relative_to(repo))

        try:
            original = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        updated = original
        if path.suffix in exts:
            updated = transform(original, path)
        elif path.name.startswith("requirements") or path.name == "package.json":
            updated = _update_manifest_text(path, original, old_pkg, new_pkg, stdlib_target)

        if updated != original:
            diff = "".join(
                difflib.unified_diff(
                    original.splitlines(keepends=True),
                    updated.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                )
            )
            patches.append(FilePatch(rel_path=rel, original=original, updated=updated, diff=diff))

    if dry_run or not patches:
        return {
            "ok": True,
            "dry_run": dry_run,
            "from": old_pkg,
            "to": new_pkg,
            "files_changed": len(patches),
            "rolled_back": False,
            "baseline_tests": baseline_tests,
            "post_tests": None,
            "patches": [{"file": p.rel_path, "diff": p.diff} for p in patches],
        }

    # Write backup snapshot before editing
    backup_dir = repo / ".divorce-backup"
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    for p in patches:
        dst = backup_dir / p.rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(p.original, encoding="utf-8")

    # Apply changes
    for p in patches:
        (repo / p.rel_path).write_text(p.updated, encoding="utf-8")

    post_tests = None
    rolled_back = False
    if not skip_tests:
        post_tests = run_tests(repo, test_cmd)
        if not post_tests["passed"] and rollback_on_failure:
            for p in patches:
                (repo / p.rel_path).write_text(p.original, encoding="utf-8")
            rolled_back = True

    if backup_dir.exists() and (post_tests is None or post_tests["passed"] or rolled_back):
        shutil.rmtree(backup_dir, ignore_errors=True)

    return {
        "ok": (post_tests is None) or post_tests["passed"],
        "dry_run": False,
        "from": old_pkg,
        "to": new_pkg,
        "files_changed": 0 if rolled_back else len(patches),
        "rolled_back": rolled_back,
        "baseline_tests": baseline_tests,
        "post_tests": post_tests,
        "patches": [{"file": p.rel_path, "diff": p.diff} for p in patches],
    }
