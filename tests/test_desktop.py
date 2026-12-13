"""Tests for Phase 3 native desktop window shell, mode resolution, and native .terx file picker."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from holley_can.desktop import (
    DesktopJsApi,
    _default_holley_tune_dir,
    is_desktop_available,
    resolve_display_mode,
    wait_for_server,
)


def test_resolve_display_mode_explicit_modes():
    assert resolve_display_mode("headless") == "headless"
    assert resolve_display_mode("browser") == "browser"


def test_resolve_display_mode_desktop_fallback_when_unavailable():
    with patch("holley_can.desktop.is_desktop_available", return_value=False):
        assert resolve_display_mode("desktop") == "browser"
        assert resolve_display_mode("auto") == "browser"


def test_resolve_display_mode_desktop_when_available():
    with patch("holley_can.desktop.is_desktop_available", return_value=True):
        assert resolve_display_mode("desktop") == "desktop"
        with patch("holley_can.desktop.sys.platform", "win32"):
            assert resolve_display_mode("auto") == "desktop"
        with patch("holley_can.desktop.sys.platform", "linux"):
            assert resolve_display_mode("auto") == "browser"


def test_is_desktop_available_reflects_pywebview_install():
    assert is_desktop_available() is True


def test_wait_for_server_returns_false_on_unreachable_port():
    assert wait_for_server("http://127.0.0.1:1", timeout_s=0.2, poll_interval_s=0.05) is False


def test_default_holley_tune_dir_prefers_existing_watch_dir(tmp_path):
    custom_dir = tmp_path / "MyHolleyTunes"
    custom_dir.mkdir()
    assert _default_holley_tune_dir([str(custom_dir)]) == str(custom_dir)


def test_desktop_js_api_browse_terx_handles_cancel_invalid_and_selected(tmp_path):
    allowed: list[str] = []
    fake_app = SimpleNamespace(state=SimpleNamespace(extra_allowed_dirs=allowed, watch_dirs=[str(tmp_path)]))
    api = DesktopJsApi(fake_app)

    # Cancel returns cancelled without mutating allowed dirs
    with patch("holley_can.desktop._open_native_terx_dialog_win32", return_value=None):
        assert api.browse_terx() == {"status": "cancelled"}
        assert allowed == []

    # Non-.terx extension returns error without mutating allowed dirs
    wrong_file = tmp_path / "notes.txt"
    wrong_file.write_text("hi", encoding="utf-8")
    with patch("holley_can.desktop._open_native_terx_dialog_win32", return_value=str(wrong_file)):
        res = api.browse_terx()
        assert res["status"] == "error"
        assert ".terx" in res["message"]
        assert allowed == []

    # Valid .terx file returns selected and authorizes its parent directory
    tune_file = tmp_path / "race_tune.terx"
    tune_file.write_bytes(b"placeholder")
    with patch("holley_can.desktop._open_native_terx_dialog_win32", return_value=str(tune_file)):
        res = api.browse_terx()
        assert res == {"status": "selected", "path": str(tune_file)}
        assert str(tmp_path) in allowed
