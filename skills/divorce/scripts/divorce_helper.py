#!/usr/bin/env python3
"""Portable helper entrypoint for agents invoking Dependency Divorce from skills/divorce/scripts/."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "src"
if SRC.exists() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    from dependency_divorce.cli import main
except ImportError as exc:
    sys.stderr.write(
        "dependency-divorce package not found on PYTHONPATH. "
        "Run `pip install .` from the repo root or invoke `python divorce.py`.\n"
    )
    raise SystemExit(1) from exc

if __name__ == "__main__":
    raise SystemExit(main())
