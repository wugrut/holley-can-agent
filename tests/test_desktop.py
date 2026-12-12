"""Tests for Phase 3 native desktop window shell and mode resolution."""

from __future__ import annotations

from unittest.mock import patch

from holley_can.desktop import is_desktop_available, resolve_display_mode, wait_for_server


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
