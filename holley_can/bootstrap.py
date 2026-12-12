"""
bootstrap.py — Canonical runtime assembly for the Holley EFI Copilot web dashboard.

Shared by both portable_entry.py (Windows / standalone .exe) and main.py (headless Linux)
so listener, storage, alert engine, broadcaster, and FastAPI wiring live in one place.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Any, Optional

from fastapi import FastAPI

from .agent_api import DashboardBroadcaster, create_app
from .alerts import AlertConfig, AlertEngine
from .listener import CANListener
from .storage import TimeSeriesStorage


@dataclass
class DashboardRuntime:
    """Wired runtime components for the FastAPI dashboard server."""

    app: FastAPI
    listener: CANListener
    storage: TimeSeriesStorage
    alert_engine: AlertEngine
    broadcaster: DashboardBroadcaster


def build_dashboard_runtime(
    interface: Optional[str] = None,
    channel: Optional[str] = None,
    bitrate: int = 1_000_000,
    config_dict: Optional[dict[str, Any]] = None,
    receive_own_messages: bool = False,
) -> DashboardRuntime:
    """
    Construct and wire CANListener, TimeSeriesStorage, AlertEngine,
    DashboardBroadcaster, and the FastAPI app from a single config dict.
    """
    from app.hardware.factory import default_channel_for_interface

    cfg = config_dict or {}
    storage_cfg = cfg.get("storage", {})
    alert_cfg = cfg.get("alerts", {})
    dash_cfg = cfg.get("dashboard", {})
    api_cfg = cfg.get("api", {})

    resolved_interface = interface or ("holley" if sys.platform == "win32" else "socketcan")
    resolved_channel = channel or default_channel_for_interface(resolved_interface)

    if resolved_interface in ("simulator", "virtual"):
        resolved_interface = "simulator"
        if not resolved_channel or resolved_channel in ("sim_virtual0", "sim_channel"):
            resolved_channel = "multi_cycle"

    listener = CANListener(
        interface=resolved_interface,
        channel=resolved_channel,
        bitrate=bitrate,
        receive_own_messages=receive_own_messages,
    )

    db_path = storage_cfg.get("database", "./data/holley_can.db")
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    storage = TimeSeriesStorage(
        db_path=db_path,
        sample_rate_hz=storage_cfg.get("sample_rate_hz", 1.0),
        retention_days=storage_cfg.get("retention_days", 90),
        wal_mode=storage_cfg.get("wal_mode", True),
    )

    alert_config = AlertConfig(
        enabled=alert_cfg.get("enabled", True),
        lean_afr_offset=alert_cfg.get("lean_afr_offset", 0.5),
        rich_afr_offset=alert_cfg.get("rich_afr_offset", 1.0),
        timing_retard_deg=alert_cfg.get("timing_retard_deg", 3.0),
        overboost_map_kpa=alert_cfg.get("overboost_map_kpa", 250.0),
        low_voltage_v=alert_cfg.get("low_voltage_v", 13.0),
        sensor_dropout_s=alert_cfg.get("sensor_dropout_s", 1.0),
        can_error_rate_pct=alert_cfg.get("can_error_rate_pct", 1.0),
    )
    alert_engine = AlertEngine(config=alert_config)
    broadcaster = DashboardBroadcaster(update_rate_ms=dash_cfg.get("update_rate_ms", 50))

    listener.subscribe(storage.on_frame)
    listener.subscribe(alert_engine.on_frame)
    listener.subscribe(broadcaster.on_frame)

    alert_engine.on_alert(
        lambda alert: storage.log_alert(
            severity=alert.severity.value,
            alert_type=alert.alert_type,
            channel=alert.channel,
            message=alert.message,
            value=alert.value,
            threshold=alert.threshold,
        )
    )
    alert_engine.on_alert(broadcaster.on_alert)

    app = create_app(
        listener=listener,
        storage=storage,
        alert_engine=alert_engine,
        broadcaster=broadcaster,
        cors_origins=api_cfg.get("cors_origins", ["*"]),
        app_config=cfg,
    )

    return DashboardRuntime(
        app=app,
        listener=listener,
        storage=storage,
        alert_engine=alert_engine,
        broadcaster=broadcaster,
    )
