"""
security.py — Upload filename sanitization and filesystem path allow-listing for the web API.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException


def sanitize_upload_filename(filename: Optional[str], allowed_exts: tuple[str, ...]) -> str:
    """Strips directory components and validates the file extension for uploads."""
    if not filename:
        raise HTTPException(status_code=400, detail="Missing upload filename.")
    clean_name = Path(filename).name.strip()
    if not clean_name or clean_name in (".", "..") or "/" in clean_name or "\\" in clean_name:
        raise HTTPException(status_code=400, detail="Invalid upload filename.")
    if Path(clean_name).suffix.lower() not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{Path(clean_name).suffix}'. Allowed: {', '.join(allowed_exts)}",
        )
    return clean_name


def get_allowed_file_roots(extra_dirs: Optional[list[str]] = None) -> list[Path]:
    """Returns resolved filesystem roots permitted for local datalog/.terx read and download."""
    home = Path.home()
    candidates = [
        Path.cwd(),
        Path("./data"),
        home / "Documents" / "Holley",
        home / "OneDrive" / "Documents" / "Holley",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        Path(tempfile.gettempdir()),
    ]
    for d in extra_dirs or []:
        if d:
            candidates.append(Path(d))
    roots: list[Path] = []
    for c in candidates:
        try:
            roots.append(c.resolve())
        except OSError:
            continue
    return roots


def validate_allowed_path(
    raw_path: str,
    allowed_exts: tuple[str, ...],
    extra_dirs: Optional[list[str]] = None,
) -> Path:
    """Validates that a requested file path has an allowed extension and stays within permitted roots."""
    if not raw_path or "\x00" in raw_path:
        raise HTTPException(status_code=400, detail="Invalid file path.")
    try:
        resolved = Path(raw_path).resolve()
    except OSError as e:
        raise HTTPException(status_code=400, detail=f"Invalid file path: {e}")

    if resolved.suffix.lower() not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{resolved.suffix}'. Allowed: {', '.join(allowed_exts)}",
        )

    roots = get_allowed_file_roots(extra_dirs)
    for root in roots:
        try:
            resolved.relative_to(root)
            return resolved
        except ValueError:
            continue

    raise HTTPException(status_code=403, detail="Access denied: path is outside permitted Holley directories.")
