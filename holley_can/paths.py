"""
paths.py — Shared registry of user-configured Holley watch/search directories.

Populated once at startup from config.yaml (paths.watch_dirs / paths.export_dirs) so that
datalog and .terx discovery honor the same folders without hardcoded drive letters.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Union

_configured_dirs: List[Path] = []


def set_configured_dirs(dirs: Iterable[Union[str, Path]]) -> None:
    """Replace the configured directory list (non-existent entries are kept but skipped at scan time)."""
    global _configured_dirs
    seen: set[str] = set()
    result: List[Path] = []
    for d in dirs or []:
        if not d:
            continue
        p = Path(d)
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            result.append(p)
    _configured_dirs = result


def get_configured_dirs() -> List[Path]:
    """Return configured directories that currently exist on this machine."""
    return [p for p in _configured_dirs if p.exists()]
