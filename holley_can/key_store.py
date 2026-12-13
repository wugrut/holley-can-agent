"""
key_store.py — Server-side API key storage using Windows DPAPI (user-scoped encryption)
with 0600 file-permission fallback on POSIX platforms.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_KEY_FILE = Path("./data/.gemini_key.bin")


def _dpapi_protect(plaintext: bytes) -> Optional[bytes]:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        in_buf = ctypes.create_string_buffer(plaintext, len(plaintext))
        in_blob = DATA_BLOB(len(plaintext), in_buf)
        out_blob = DATA_BLOB()
        if not crypt32.CryptProtectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        ):
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception as e:
        logger.debug("DPAPI protect unavailable: %s", e)
        return None


def _dpapi_unprotect(ciphertext: bytes) -> Optional[bytes]:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        in_buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
        in_blob = DATA_BLOB(len(ciphertext), in_buf)
        out_blob = DATA_BLOB()
        if not crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        ):
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception as e:
        logger.debug("DPAPI unprotect failed: %s", e)
        return None


def save_api_key(api_key: str, path: Path = DEFAULT_KEY_FILE) -> bool:
    """Persist API key encrypted via DPAPI on Windows (or 0600 file on POSIX)."""
    cleaned = api_key.strip()
    if not cleaned:
        try:
            if path.exists():
                path.unlink()
        except OSError:
            pass
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    raw = cleaned.encode("utf-8")
    protected = _dpapi_protect(raw)
    if protected is not None:
        path.write_bytes(b"DPAPI1:" + protected)
    else:
        path.write_bytes(b"PLAIN1:" + raw)
        if os.name != "nt":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    return True


def load_api_key(path: Path = DEFAULT_KEY_FILE) -> Optional[str]:
    """Load persisted API key if present."""
    if not path.exists():
        return None
    try:
        blob = path.read_bytes()
        if blob.startswith(b"DPAPI1:"):
            raw = _dpapi_unprotect(blob[7:])
            return raw.decode("utf-8").strip() if raw else None
        if blob.startswith(b"PLAIN1:"):
            return blob[7:].decode("utf-8").strip() or None
    except Exception as e:
        logger.debug("Failed to load persisted API key: %s", e)
    return None
