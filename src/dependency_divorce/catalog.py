"""Curated dependency health catalog, live registry lookups, and counselor voice."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

COUNSELOR_OPENERS = [
    "Pull up a chair. Let's talk about the packages you're still texting at 2 AM.",
    "It's not you. Actually, it's definitely the package last updated in 2019.",
    "Time to review the prenup before this dependency takes production in the split.",
    "Some libraries grow with you. Others ghost you and leave six CVEs on the counter.",
]

VERDICT_BANDS = [
    (80, "Ghosted & Abandoned", "File the papers today. Zero commits, zero closure."),
    (60, "Irreconcilable Differences", "Deprecated or outpaced. Start packing your imports."),
    (40, "Needs Counseling", "Still breathing, but modern replacements are faster and cleaner."),
    (20, "Complicated", "Workable for now; keep an eye on the release cadence."),
    (0, "Happily Married", "Active, maintained, and returning your calls."),
]

DEFAULT_CATALOG_PATH = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "divorce"
    / "assets"
    / "alternatives.json"
)


def load_catalog(custom_path: Path | None = None) -> dict[str, Any]:
    """Load the curated alternatives catalog from JSON."""
    candidates = []
    if custom_path is not None:
        candidates.append(custom_path)
    candidates.append(DEFAULT_CATALOG_PATH)
    for path in candidates:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return {"python": {}, "javascript": {}}


def verdict_for_score(score: int) -> tuple[str, str]:
    """Map a 0-100 breakup risk score to a relationship verdict and quip."""
    for threshold, label, note in VERDICT_BANDS:
        if score >= threshold:
            return label, note
    return "Happily Married", "Active, maintained, and returning your calls."


def fetch_pypi_health(package: str, timeout: float = 4.0) -> dict[str, Any] | None:
    """Query the PyPI JSON API for latest version and release age."""
    url = f"https://pypi.org/pypi/{package}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "dependency-divorce/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None

    info = data.get("info", {})
    version = info.get("version", "")
    releases = data.get("releases", {})
    latest_files = releases.get(version, [])
    last_release_iso = None
    for entry in latest_files:
        ts = entry.get("upload_time_iso_8601") or entry.get("upload_time")
        if ts:
            last_release_iso = ts
            break

    age_days = _days_since(last_release_iso) if last_release_iso else None
    classifiers = info.get("classifiers") or []
    inactive = any("Development Status :: 7 - Inactive" in c for c in classifiers)
    return {
        "registry": "pypi",
        "latest_version": version,
        "last_release": last_release_iso,
        "age_days": age_days,
        "license": info.get("license") or "unknown",
        "summary": info.get("summary") or "",
        "yanked": bool(info.get("yanked")),
        "inactive_classifier": inactive,
        "home_page": info.get("home_page") or (info.get("project_urls") or {}).get("Homepage", ""),
    }


def fetch_npm_health(package: str, timeout: float = 4.0) -> dict[str, Any] | None:
    """Query the npm registry for latest version, deprecation, and release age."""
    safe_pkg = package.replace("/", "%2F")
    url = f"https://registry.npmjs.org/{safe_pkg}"
    req = urllib.request.Request(url, headers={"User-Agent": "dependency-divorce/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None

    dist_tags = data.get("dist-tags", {})
    latest = dist_tags.get("latest", "")
    time_map = data.get("time", {})
    last_release_iso = time_map.get(latest) or time_map.get("modified")
    latest_meta = (data.get("versions") or {}).get(latest, {})
    deprecated_msg = latest_meta.get("deprecated") or ""
    return {
        "registry": "npm",
        "latest_version": latest,
        "last_release": last_release_iso,
        "age_days": _days_since(last_release_iso) if last_release_iso else None,
        "license": latest_meta.get("license") or data.get("license") or "unknown",
        "summary": data.get("description") or "",
        "deprecated": bool(deprecated_msg),
        "deprecated_message": deprecated_msg,
    }


def _days_since(iso_timestamp: str) -> int | None:
    try:
        cleaned = iso_timestamp.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0, delta.days)
    except ValueError:
        return None
