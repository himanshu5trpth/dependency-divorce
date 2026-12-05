"""Host workspace installer for Claude, Antigravity, Codex, and Cursor."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

HOST_TARGETS = {
    "claude": Path(".claude") / "skills" / "divorce",
    "antigravity": Path(".agents") / "skills" / "divorce",
    "codex": Path(".codex") / "skills" / "divorce",
    "cursor": Path(".cursor") / "skills" / "divorce",
}


def install_host_adapter(host: str, workspace: Path) -> dict[str, Any]:
    """Copy the portable divorce skill into a target host workspace."""
    host_key = host.strip().lower()
    if host_key not in HOST_TARGETS:
        raise ValueError(
            f"Unsupported host '{host}'. Choose one of: {', '.join(sorted(HOST_TARGETS))}."
        )

    repo_root = Path(__file__).resolve().parents[2]
    src_skill = repo_root / "skills" / "divorce"
    if not src_skill.exists():
        raise FileNotFoundError(f"Portable skill directory not found at {src_skill}")

    workspace = workspace.resolve()
    dest = workspace / HOST_TARGETS[host_key]
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_skill, dest)

    command_hint = {
        "claude": "/divorce",
        "antigravity": "/divorce",
        "codex": "$divorce",
        "cursor": "/divorce",
    }[host_key]

    return {
        "ok": True,
        "host": host_key,
        "installed_to": str(dest),
        "command": command_hint,
    }
