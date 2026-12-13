"""
Hardware diagnostics & transceiver management routes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI

from ..schemas import (
    HardwareAdaptersResponse,
    HardwareDiagnosticsLogResponse,
    HardwareReconnectRequest,
    HardwareReconnectResponse,
    HardwareStatusResponse,
)


logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    listener = ctx.listener

    # ── Hardware Diagnostics & Transceiver API ──────────────────────────

    @app.get("/api/hardware/status", response_model=HardwareStatusResponse)
    async def get_hardware_status():
        """Returns live hardware transceiver state, error frames, and discovery status."""
        lock_info = {"locked": False, "processes": []}
        try:
            from app.hardware.detection import check_holley_software_lock
            lock_info = await asyncio.to_thread(check_holley_software_lock)
        except Exception:
            pass
        return {
            "interface": getattr(listener, "interface", "unknown"),
            "channel": getattr(listener, "channel", "unknown"),
            "bitrate": getattr(listener, "bitrate", 1_000_000),
            "is_running": getattr(listener, "_running", False),
            "ecu_serial": listener.ecu_serial,
            "winusb_lock": lock_info,
            "stats": listener.stats,
        }

    @app.get("/api/hardware/diagnostics_log", response_model=HardwareDiagnosticsLogResponse)
    async def get_hardware_diagnostics_log():
        """Returns a formatted connection diagnostic report + recent log lines for troubleshooting."""
        lock_info: dict[str, Any] = {"locked": False, "processes": []}
        adapters: list[dict[str, Any]] = []
        try:
            from app.hardware.detection import check_holley_software_lock, discover_available_adapters
            lock_info, adapters = await asyncio.to_thread(
                lambda: (check_holley_software_lock(), discover_available_adapters())
            )
        except Exception as e:
            adapters = [{"error": str(e)}]

        log_tail = ""
        log_path_used = None
        candidates = [
            Path(sys.executable).parent / "logs" / "holley_copilot.log",
            Path(__file__).resolve().parent.parent / "logs" / "holley_copilot.log",
            Path.cwd() / "logs" / "holley_copilot.log",
        ]
        for candidate in candidates:
            if candidate.exists():
                log_path_used = str(candidate)
                try:
                    lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
                    log_tail = "\n".join(lines[-120:])
                except Exception as e:
                    log_tail = f"Error reading log: {e}"
                break

        report_lines = [
            "=== HOLLEY EFI COPILOT CONNECTION DIAGNOSTIC REPORT ===",
            f"Interface: {getattr(listener, 'interface', 'unknown')} | Channel: {getattr(listener, 'channel', 'unknown')} | Bitrate: {getattr(listener, 'bitrate', 1_000_000)}",
            f"Listener Running: {getattr(listener, '_running', False)} | ECU Serial: {getattr(listener, 'ecu_serial', None)}",
            f"Stats: {json.dumps(getattr(listener, 'stats', {}), default=str)}",
            f"WinUSB Lock: {json.dumps(lock_info, default=str)}",
            f"Adapters: {json.dumps(adapters, indent=2, default=str)}",
            f"Log File: {log_path_used or 'Not created yet (run via Holley_EFI_Copilot.exe or portable_entry.py)'}",
            "--- RECENT LOG LINES ---",
            log_tail or "(no log lines recorded)",
        ]
        return {
            "status": "success",
            "log_path": log_path_used,
            "text_report": "\n".join(report_lines),
        }

    @app.get("/api/hardware/adapters", response_model=HardwareAdaptersResponse)
    async def get_hardware_adapters():
        """Scans the host system for physical and virtual CAN hardware interfaces."""
        try:
            from app.hardware.detection import discover_available_adapters
            detected = await asyncio.to_thread(discover_available_adapters)
        except Exception as e:
            detected = [{"adapter_type": "unknown", "name": f"Scan error: {e}", "available": False}]

        return {
            "current_interface": getattr(listener, "interface", "unknown"),
            "current_channel": getattr(listener, "channel", "unknown"),
            "bitrate": getattr(listener, "bitrate", 1_000_000),
            "is_running": getattr(listener, "_running", False),
            "adapters": detected,
        }

    @app.post("/api/hardware/reconnect", response_model=HardwareReconnectResponse)
    async def reconnect_hardware(payload: Optional[HardwareReconnectRequest] = None):
        """Probes, restarts, or dynamically switches the CAN hardware listener."""
        try:
            target_iface = None
            target_chan = None
            if payload is not None:
                target_iface = payload.adapter_type or payload.interface
                target_chan = payload.channel

            # Fallback auto-selection: on Windows, if interface is socketcan or empty, switch to holley
            if not target_iface:
                current_iface = getattr(listener, "interface", "")
                if sys.platform == "win32" and current_iface in ("socketcan", "unknown", ""):
                    target_iface = "holley"
                    target_chan = "HOLLEY_USBCAN_0"
                else:
                    target_iface = current_iface or ("holley" if sys.platform == "win32" else "socketcan")
                    target_chan = getattr(listener, "channel", "HOLLEY_USBCAN_0" if sys.platform == "win32" else "can0")

            if not target_chan:
                from app.hardware.factory import default_channel_for_interface
                target_chan = default_channel_for_interface(target_iface)

            if hasattr(listener, "switch_interface"):
                await listener.switch_interface(target_iface, target_chan, getattr(listener, "bitrate", 1_000_000))
            else:
                await listener.stop()
                listener.interface = target_iface
                listener.channel = target_chan
                await listener.start()

            return {
                "status": "success",
                "message": f"Hardware transceiver active on {listener.interface} ({listener.channel}).",
                "interface": listener.interface,
                "channel": listener.channel,
                "stats": listener.stats,
            }
        except Exception as e:
            err_msg = str(e)
            try:
                from app.hardware.detection import check_holley_software_lock
                lock_info = await asyncio.to_thread(check_holley_software_lock)
                if lock_info["locked"]:
                    err_msg = f"{err_msg} — {lock_info['hint']}"
            except Exception:
                pass
            logger.error("Hardware reconnect error: %s", err_msg)
            return {"status": "error", "message": err_msg}
