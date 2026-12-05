"""Research modern alternatives for outdated or abandoned dependencies."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .catalog import fetch_npm_health, fetch_pypi_health, load_catalog
from .scanner import normalize_pkg


def research_package(
    package: str,
    ecosystem: str = "auto",
    offline: bool = False,
    catalog_path: Path | None = None,
) -> dict[str, Any]:
    """Research modern replacements, API mapping notes, and live registry health."""
    catalog = load_catalog(catalog_path)
    eco = _resolve_ecosystem(package, ecosystem, catalog)
    norm = normalize_pkg(package, eco)
    entry = catalog.get(eco, {}).get(norm) or catalog.get(eco, {}).get(package.lower())

    current_health = None
    if not offline and (not entry or not entry.get("stdlib_deprecated")):
        current_health = (
            fetch_pypi_health(package) if eco == "python" else fetch_npm_health(package)
        )

    alternatives: list[dict[str, Any]] = []
    if entry:
        for alt in entry.get("alternatives", []):
            alt_item = dict(alt)
            if not offline and not alt_item.get("stdlib", False):
                alt_health = (
                    fetch_pypi_health(alt_item["name"])
                    if eco == "python"
                    else fetch_npm_health(alt_item["name"])
                )
                if alt_health:
                    alt_item["live_health"] = {
                        "latest_version": alt_health.get("latest_version"),
                        "age_days": alt_health.get("age_days"),
                        "license": alt_health.get("license"),
                    }
            alternatives.append(alt_item)

    return {
        "package": package,
        "normalized": norm,
        "ecosystem": eco,
        "in_catalog": entry is not None,
        "status": (entry or {}).get("status", "unknown"),
        "reason": (entry or {}).get(
            "reason",
            "Not in the curated breakup catalog. Inspect live registry health and community adoption before migrating.",
        ),
        "current_health": current_health,
        "alternatives": alternatives,
        "api_mapping": (entry or {}).get("api_mapping", []),
        "caveats": (entry or {}).get("caveats", []),
    }


def _resolve_ecosystem(package: str, ecosystem: str, catalog: dict[str, Any]) -> str:
    if ecosystem in {"python", "javascript"}:
        return ecosystem
    low = package.lower()
    norm_py = normalize_pkg(package, "python")
    if norm_py in catalog.get("python", {}) or low in catalog.get("python", {}):
        return "python"
    if low in catalog.get("javascript", {}):
        return "javascript"
    return "python"
