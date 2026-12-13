"""
desktop.py — Native desktop window shell (pywebview / Edge WebView2) with browser fallback.

Runs the FastAPI/Uvicorn server on a background thread, waits for readiness,
opens a dedicated dark-themed desktop window, and triggers clean Uvicorn shutdown
when the window is closed (preventing orphaned processes or lingering WinUSB locks).
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from typing import Any, Optional

import uvicorn

logger = logging.getLogger("holley_can.desktop")

DEFAULT_TITLE = "Holley EFI Intelligence Copilot — Terminator X / X MAX"


def is_desktop_available() -> bool:
    """Return True if pywebview is importable in the current Python environment."""
    return importlib.util.find_spec("webview") is not None


def resolve_display_mode(mode: str = "auto") -> str:
    """Resolve requested UI mode ('auto', 'desktop', 'browser', 'headless')."""
    normalized = (mode or "auto").lower()
    if normalized == "headless":
        return "headless"
    if normalized == "browser":
        return "browser"
    if normalized == "desktop":
        if is_desktop_available():
            return "desktop"
        logger.warning("pywebview is not installed; falling back to system browser.")
        return "browser"
    # auto: prefer native desktop window on Windows when pywebview is installed
    if sys.platform == "win32" and is_desktop_available():
        return "desktop"
    return "browser"


def wait_for_server(url: str, timeout_s: float = 10.0, poll_interval_s: float = 0.15) -> bool:
    """Poll a local HTTP URL until it responds or timeout expires."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status < 500:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(poll_interval_s)
    return False


def _default_holley_tune_dir(watch_dirs: Optional[list[str]] = None) -> str:
    """Return the most likely Holley calibration folder to start a native file dialog in."""
    home = Path.home()
    candidates: list[Path] = []
    for d in watch_dirs or []:
        if d:
            candidates.append(Path(d))
    candidates.extend([
        home / "Documents" / "Holley" / "Terminator X V3",
        home / "Documents" / "Holley",
        home / "OneDrive" / "Documents" / "Holley" / "Terminator X V3",
        home / "OneDrive" / "Documents" / "Holley",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        home,
    ])
    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_dir():
                return str(candidate)
        except OSError:
            continue
    return ""


def _open_native_terx_dialog_win32(initial_dir: str = "") -> Optional[str]:
    """
    Open the native Windows Explorer Open File dialog filtered to Holley .terx files.
    Runs inside a dedicated STA-initialized thread so it works reliably from pywebview js_api.
    """
    if sys.platform != "win32":
        return None

    import ctypes
    from ctypes import wintypes

    class _OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", wintypes.LPVOID),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", wintypes.LPVOID),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    result_box: dict[str, Optional[str]] = {"path": None}

    def _run_sta_dialog() -> None:
        ole32 = ctypes.windll.ole32
        comdlg32 = ctypes.windll.comdlg32
        user32 = ctypes.windll.user32

        # COINIT_APARTMENTTHREADED = 0x2
        hr = ole32.CoInitializeEx(None, 0x2)
        need_uninit = hr in (0, 1)
        try:
            file_buf = ctypes.create_unicode_buffer(4096)
            filter_str = "Holley Terminator X Tunes (*.terx)\0*.terx\0All Files (*.*)\0*.*\0\0"
            filter_buf = ctypes.create_unicode_buffer(filter_str)
            title_buf = ctypes.create_unicode_buffer("Open Holley Terminator X Calibration (.terx)")
            init_buf = ctypes.create_unicode_buffer(initial_dir) if initial_dir else None

            ofn = _OPENFILENAMEW()
            ofn.lStructSize = ctypes.sizeof(_OPENFILENAMEW)
            ofn.hwndOwner = user32.GetForegroundWindow()
            ofn.lpstrFilter = ctypes.cast(filter_buf, wintypes.LPCWSTR)
            ofn.nFilterIndex = 1
            ofn.lpstrFile = ctypes.cast(file_buf, wintypes.LPWSTR)
            ofn.nMaxFile = 4096
            ofn.lpstrInitialDir = ctypes.cast(init_buf, wintypes.LPCWSTR) if init_buf is not None else None
            ofn.lpstrTitle = ctypes.cast(title_buf, wintypes.LPCWSTR)
            # OFN_EXPLORER | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
            ofn.Flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008
            ofn.lpstrDefExt = "terx"

            if comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
                selected = file_buf.value.strip()
                if selected:
                    result_box["path"] = selected
        except Exception as exc:
            logger.warning("Native Windows .terx file dialog failed: %s", exc)
        finally:
            if need_uninit:
                ole32.CoUninitialize()

    t = threading.Thread(target=_run_sta_dialog, name="win32-open-terx-dialog", daemon=True)
    t.start()
    t.join()
    return result_box["path"]


class DesktopJsApi:
    """JS bridge exposed to the pywebview desktop window for native OS interactions."""

    def __init__(self, app: Any) -> None:
        self._app = app

    def browse_terx(self) -> dict[str, Any]:
        """Prompt the user with a native file picker to choose a .terx calibration file."""
        watch_dirs = list(getattr(getattr(self._app, "state", None), "watch_dirs", None) or [])
        initial_dir = _default_holley_tune_dir(watch_dirs)
        chosen = _open_native_terx_dialog_win32(initial_dir=initial_dir)
        if not chosen:
            return {"status": "cancelled"}

        chosen_path = Path(chosen)
        if not chosen_path.exists():
            return {"status": "error", "message": f"File not found: {chosen}"}
        if chosen_path.suffix.lower() != ".terx":
            return {"status": "error", "message": "Please select a Holley Terminator X (.terx) calibration file."}

        # Authorize the parent directory of this explicitly user-selected file for /api/terx/load & export
        app_state = getattr(self._app, "state", None)
        extra_dirs = getattr(app_state, "extra_allowed_dirs", None)
        parent_str = str(chosen_path.parent)
        if isinstance(extra_dirs, list) and parent_str not in extra_dirs:
            extra_dirs.append(parent_str)
        return {"status": "selected", "path": str(chosen_path)}


def run_dashboard_server(
    app: Any,
    host: str = "127.0.0.1",
    port: int = 8420,
    mode: str = "auto",
    title: str = DEFAULT_TITLE,
    width: int = 1440,
    height: int = 900,
) -> None:
    """
    Launch Uvicorn + either a native pywebview desktop window, a system browser tab,
    or headless server mode.
    """
    resolved_mode = resolve_display_mode(mode)
    browser_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    base_url = f"http://{browser_host}:{port}"
    health_url = f"{base_url}/api/health"

    if resolved_mode == "headless":
        uvicorn.run(app, host=host, port=port, log_level="info")
        return

    if resolved_mode == "browser":
        def _open_when_ready() -> None:
            if wait_for_server(health_url, timeout_s=10.0):
                webbrowser.open(base_url)
            else:
                logger.warning("Server did not respond within 10s; opening browser anyway.")
                webbrowser.open(base_url)

        threading.Thread(target=_open_when_ready, daemon=True).start()
        uvicorn.run(app, host=host, port=port, log_level="info")
        return

    # Native desktop window mode (pywebview)
    import webview

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        use_colors=False,
    )
    server = uvicorn.Server(config)
    # Disable Uvicorn's own signal handlers since it runs on a worker thread
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    server_thread = threading.Thread(target=server.run, name="uvicorn-dashboard", daemon=True)
    server_thread.start()

    if not wait_for_server(health_url, timeout_s=12.0):
        logger.warning("Dashboard server readiness timed out; opening window anyway.")

    try:
        desktop_api = DesktopJsApi(app)
        webview.create_window(
            title=title,
            url=base_url,
            width=width,
            height=height,
            min_size=(1024, 680),
            background_color="#0c0d10",
            js_api=desktop_api,
        )
        webview.start()
    except Exception as exc:
        # WebView2 runtime missing or GUI init failed: fall back gracefully to system browser
        logger.warning(
            "Native desktop window failed (%s); falling back to system browser at %s",
            exc,
            base_url,
        )
        webbrowser.open(base_url)
        try:
            server_thread.join()
        except KeyboardInterrupt:
            pass
    finally:
        logger.info("Desktop window closed; shutting down dashboard server...")
        server.should_exit = True
        server_thread.join(timeout=4.0)


def show_fatal_error_dialog(title: str, message: str) -> None:
    """Display a native Windows message box on fatal errors when running without a console."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
        except Exception:
            pass
