"""Dependency manifest parser, source import custody mapper, and risk scorer."""

from __future__ import annotations

import ast
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .catalog import fetch_npm_health, fetch_pypi_health, load_catalog, verdict_for_score

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".divorce-backup",
    "dist",
    "build",
    ".tox",
}

REQ_LINE_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*(?:\[[^\]]+\])?\s*([<>=!~].*)?$")
JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\))"""
)
GO_REQUIRE_RE = re.compile(r"^\s*([a-zA-Z0-9._/-]+)\s+(v[0-9][^\s]*)$")


@dataclass
class UsageSite:
    file: str
    line: int
    statement: str
    symbols: list[str] = field(default_factory=list)


@dataclass
class DependencyFinding:
    name: str
    ecosystem: str
    spec: str
    manifest: str
    risk_score: int
    verdict: str
    counselor_note: str
    reasons: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    codemod_available: bool = False
    usage_sites: list[UsageSite] = field(default_factory=list)
    live_health: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ecosystem": self.ecosystem,
            "spec": self.spec,
            "manifest": self.manifest,
            "risk_score": self.risk_score,
            "verdict": self.verdict,
            "counselor_note": self.counselor_note,
            "reasons": self.reasons,
            "alternatives": self.alternatives,
            "codemod_available": self.codemod_available,
            "usage_count": len(self.usage_sites),
            "usage_sites": [
                {
                    "file": u.file,
                    "line": u.line,
                    "statement": u.statement,
                    "symbols": u.symbols,
                }
                for u in self.usage_sites
            ],
            "live_health": self.live_health,
        }


def normalize_pkg(name: str, ecosystem: str) -> str:
    if ecosystem == "python":
        return re.sub(r"[-_.]+", "-", name).lower()
    return name.strip().lower()


def parse_manifests(repo: Path) -> list[dict[str, str]]:
    """Discover dependencies declared in Python, JS/TS, and Go manifests."""
    deps: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(name: str, ecosystem: str, spec: str, manifest: Path) -> None:
        norm = normalize_pkg(name, ecosystem)
        key = (ecosystem, norm)
        if not norm or key in seen:
            return
        seen.add(key)
        deps.append(
            {
                "name": name.strip(),
                "normalized": norm,
                "ecosystem": ecosystem,
                "spec": spec.strip() or "*",
                "manifest": str(manifest.relative_to(repo)),
            }
        )

    for req_file in sorted(repo.glob("requirements*.txt")):
        for raw in req_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            m = REQ_LINE_RE.match(line)
            if m:
                add(m.group(1), "python", (m.group(2) or "").strip(), req_file)

    pyproject = repo / "pyproject.toml"
    if pyproject.exists():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError:
            data = {}
        project_deps = (data.get("project") or {}).get("dependencies") or []
        opt_deps = (data.get("project") or {}).get("optional-dependencies") or {}
        all_py = list(project_deps)
        for group in opt_deps.values():
            if isinstance(group, list):
                all_py.extend(group)
        for item in all_py:
            if isinstance(item, str):
                m = REQ_LINE_RE.match(item.split(";", 1)[0].strip())
                if m:
                    add(m.group(1), "python", (m.group(2) or "").strip(), pyproject)

    package_json = repo / "package.json"
    if package_json.exists():
        try:
            pkg_data = json.loads(package_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pkg_data = {}
        for section in ("dependencies", "devDependencies"):
            for name, spec in (pkg_data.get(section) or {}).items():
                add(name, "javascript", str(spec), package_json)

    go_mod = repo / "go.mod"
    if go_mod.exists():
        in_block = False
        for raw in go_mod.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.split("//", 1)[0].strip()
            if line.startswith("require ("):
                in_block = True
                continue
            if in_block and line == ")":
                in_block = False
                continue
            if line.startswith("require "):
                line = line[len("require ") :].strip()
            if in_block or raw.strip().startswith("require "):
                m = GO_REQUIRE_RE.match(line)
                if m:
                    add(m.group(1), "go", m.group(2), go_mod)

    return deps


def scan_source_imports(repo: Path) -> dict[str, list[UsageSite]]:
    """Scan Python and JS/TS source files for import statements (custody map)."""
    usage: dict[str, list[UsageSite]] = {}

    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.relative_to(repo).parts):
            continue
        rel = str(path.relative_to(repo))

        if path.suffix == ".py":
            _scan_python_file(path, rel, usage)
        elif path.suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            _scan_js_file(path, rel, usage)

    return usage


def _scan_python_file(path: Path, rel: str, usage: dict[str, list[UsageSite]]) -> None:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel)
    except (SyntaxError, OSError, UnicodeDecodeError):
        return
    lines = source.splitlines()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0].lower()
                stmt = lines[node.lineno - 1].strip() if 0 < node.lineno <= len(lines) else f"import {alias.name}"
                usage.setdefault(root, []).append(
                    UsageSite(file=rel, line=node.lineno, statement=stmt, symbols=[alias.asname or alias.name])
                )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0].lower()
            stmt = lines[node.lineno - 1].strip() if 0 < node.lineno <= len(lines) else f"from {node.module} import ..."
            symbols = [a.name for a in node.names]
            usage.setdefault(root, []).append(
                UsageSite(file=rel, line=node.lineno, statement=stmt, symbols=symbols)
            )


def _scan_js_file(path: Path, rel: str, usage: dict[str, list[UsageSite]]) -> None:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return
    for idx, line in enumerate(lines, start=1):
        for m in JS_IMPORT_RE.finditer(line):
            mod = m.group(1) or m.group(2) or ""
            if not mod or mod.startswith("."):
                continue
            pkg = "/".join(mod.split("/")[:2]) if mod.startswith("@") else mod.split("/", 1)[0]
            usage.setdefault(pkg.lower(), []).append(
                UsageSite(file=rel, line=idx, statement=line.strip(), symbols=[mod])
            )


def audit_repository(
    repo: Path,
    offline: bool = False,
    catalog_path: Path | None = None,
    supported_codemods: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Audit a repository for outdated, abandoned, or replaceable dependencies."""
    repo = repo.resolve()
    catalog = load_catalog(catalog_path)
    manifests = parse_manifests(repo)
    usage_map = scan_source_imports(repo)
    codemod_sources = {pair[0] for pair in (supported_codemods or set())}

    # Also detect stdlib-deprecated imports used directly in Python files without a manifest entry
    declared_norms = {(d["ecosystem"], d["normalized"]) for d in manifests}
    for mod_name, sites in usage_map.items():
        if ("python", mod_name) not in declared_norms and mod_name in catalog.get("python", {}):
            entry = catalog["python"][mod_name]
            if entry.get("stdlib_deprecated"):
                manifests.append(
                    {
                        "name": mod_name,
                        "normalized": mod_name,
                        "ecosystem": "python",
                        "spec": "stdlib",
                        "manifest": sites[0].file,
                    }
                )
                declared_norms.add(("python", mod_name))

    findings: list[DependencyFinding] = []
    for dep in manifests:
        eco = dep["ecosystem"]
        norm = dep["normalized"]
        eco_catalog = catalog.get(eco, {})
        cat_entry = eco_catalog.get(norm) or eco_catalog.get(dep["name"].lower())

        # Match usage sites by normalized name, underscore variant, or catalog import aliases
        aliases = {norm, norm.replace("-", "_"), dep["name"].lower()}
        if cat_entry:
            aliases.update(a.lower() for a in cat_entry.get("import_names", []))
        sites: list[UsageSite] = []
        for alias in aliases:
            sites.extend(usage_map.get(alias, []))

        live_health = None
        if not offline and dep["spec"] != "stdlib":
            if eco == "python":
                live_health = fetch_pypi_health(dep["name"])
            elif eco == "javascript":
                live_health = fetch_npm_health(dep["name"])

        score, reasons = _score_dependency(cat_entry, live_health)
        verdict, note = verdict_for_score(score)
        alternatives = [alt["name"] for alt in (cat_entry or {}).get("alternatives", [])]
        has_codemod = norm in codemod_sources or dep["name"].lower() in codemod_sources

        findings.append(
            DependencyFinding(
                name=dep["name"],
                ecosystem=eco,
                spec=dep["spec"],
                manifest=dep["manifest"],
                risk_score=score,
                verdict=verdict,
                counselor_note=note,
                reasons=reasons,
                alternatives=alternatives,
                codemod_available=has_codemod,
                usage_sites=sites,
                live_health=live_health,
            )
        )

    findings.sort(key=lambda f: (-f.risk_score, f.name.lower()))
    flagged = [f for f in findings if f.risk_score >= 40]
    return {
        "repo": str(repo),
        "total_dependencies": len(findings),
        "flagged_count": len(flagged),
        "codemod_ready_count": sum(1 for f in flagged if f.codemod_available),
        "offline": offline,
        "findings": [f.to_dict() for f in findings],
    }


def _score_dependency(
    cat_entry: dict[str, Any] | None,
    live_health: dict[str, Any] | None,
) -> tuple[int, list[str]]:
    score = 10
    reasons: list[str] = []

    if cat_entry:
        score = max(score, int(cat_entry.get("base_risk", 50)))
        if cat_entry.get("reason"):
            reasons.append(cat_entry["reason"])
        if cat_entry.get("status"):
            reasons.append(f"Catalog status: {cat_entry['status']}")

    if live_health:
        age_days = live_health.get("age_days")
        if live_health.get("deprecated"):
            score = max(score, 90)
            msg = live_health.get("deprecated_message") or "Marked deprecated in registry"
            reasons.append(f"Registry deprecated: {msg}")
        if live_health.get("inactive_classifier"):
            score = max(score, 85)
            reasons.append("PyPI classifier marks package as Inactive")
        if live_health.get("yanked"):
            score = max(score, 80)
            reasons.append("Latest release is yanked on PyPI")
        if isinstance(age_days, int):
            if age_days >= 1095:
                score = max(score, 78)
                reasons.append(f"Last release was {age_days // 365} years ago")
            elif age_days >= 730:
                score = max(score, 58)
                reasons.append(f"Last release was {age_days // 365} years ago")
            elif age_days <= 180 and not cat_entry:
                score = min(score, 15)
                reasons.append("Active release within the last 6 months")

    if not reasons:
        reasons.append("No deprecation flags detected")

    return min(100, max(0, score)), reasons
