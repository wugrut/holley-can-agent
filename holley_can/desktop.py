"""
desktop.py — Native desktop window shell (pywebview / Edge WebView2) with browser fallback.

Runs the FastAPI/Uvicorn server on a background thread, waits for readiness,
opens a dedicated dark-themed desktop window, and triggers clean Uvicorn shutdown
when the window is closed (preventing orphaned processes or lingering WinUSB locks).
"""

from __future__ import annotations

import importlib.util
import logging
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from typing import Any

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
        webview.create_window(
            title=title,
            url=base_url,
            width=width,
            height=height,
            min_size=(1024, 680),
            background_color="#0c0d10",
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
