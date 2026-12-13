"""
Core telemetry REST routes: dashboard page, live channels, history, alerts, health, catalog.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

from ..protocol import CHANNEL_MAP
from ..schemas import (
    AlertsResponse,
    AvailableChannelsResponse,
    ChannelsCatalogResponse,
    DiscoveryResponse,
    HealthResponse,
    HistoryResponse,
    LiveTelemetryResponse,
)

logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    listener = ctx.listener
    storage = ctx.storage
    alert_engine = ctx.alert_engine

    # ── REST Endpoints ──────────────────────────────────────────────────

    @app.get("/", response_class=HTMLResponse)
    async def dashboard():
        """Serve the main dashboard page."""
        index_path = ctx.static_dir / "index.html"
        if index_path.exists():
            return HTMLResponse(
                content=index_path.read_text(encoding="utf-8"),
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
        return HTMLResponse(
            content="<h1>Holley CAN Agent</h1><p>Dashboard not found. Check static/index.html.</p>"
        )

    @app.get("/api/live", response_model=LiveTelemetryResponse)
    async def get_live_data():
        """Current snapshot of all decoded channels."""
        return {
            "channels": listener.get_live_snapshot(),
            "timestamp": time.time(),
            "ecu_serial": listener.ecu_serial,
        }

    @app.get("/api/live/{channel}")
    async def get_live_channel(channel: str):
        """Single channel current value."""
        value = listener.get_channel_value(channel)
        if value is None:
            return {"error": f"Channel '{channel}' not found", "available": list(listener.get_live_snapshot().keys())}
        snapshot = listener.get_live_snapshot().get(channel, {})
        return {"channel": channel, **snapshot}

    @app.get("/api/history", response_model=HistoryResponse)
    async def get_history(
        channel: str = Query(..., description="Channel name"),
        start: Optional[float] = Query(None, description="Start time (UNIX epoch)"),
        end: Optional[float] = Query(None, description="End time (UNIX epoch)"),
        limit: int = Query(1000, le=10000),
        aggregation: Optional[str] = Query(None, pattern="^(avg|min|max)$"),
        bucket_seconds: int = Query(60, ge=1, le=86400),
    ):
        """Query historical data with optional aggregation."""
        data = await storage.query_history(
            channel=channel,
            start_time=start,
            end_time=end,
            limit=limit,
            aggregation=aggregation,
            bucket_seconds=bucket_seconds,
        )
        return {
            "channel": channel,
            "count": len(data),
            "data": data,
        }

    @app.get("/api/alerts", response_model=AlertsResponse)
    async def get_alerts(
        active_only: bool = Query(False),
        limit: int = Query(50, le=500),
        since: Optional[float] = Query(None),
    ):
        """Get current active and historical alerts."""
        active = alert_engine.get_active_alerts() if alert_engine is not None else []
        recent = [] if active_only else await storage.query_alerts(limit=limit, since=since)
        return {
            "active": active,
            "recent": recent,
        }

    @app.get("/api/discovery", response_model=DiscoveryResponse)
    async def get_discovery():
        """List all discovered CAN IDs and their mappings."""
        return {
            "channels": listener.get_discovery_info(),
            "ecu_serial": listener.ecu_serial,
        }

    @app.get("/api/health", response_model=HealthResponse)
    async def get_health():
        """System health: CAN bus status, error rate, buffer depth, DB stats."""
        db_stats = await storage.get_db_stats()
        return {
            "can": listener.stats,
            "database": db_stats,
            "timestamp": time.time(),
        }

    @app.get("/api/history/channels", response_model=AvailableChannelsResponse)
    async def get_available_channels():
        """List all channels that have historical data."""
        snapshot = listener.get_live_snapshot()
        return {
            "channels": [
                {"name": name, "label": info.get("label", name), "unit": info.get("unit", "")}
                for name, info in snapshot.items()
            ]
        }

    @app.get("/api/channels/catalog", response_model=ChannelsCatalogResponse)
    async def get_channels_catalog():
        """Returns all 86 reverse-engineered Holley CAN channels with categories and units."""
        channels = []
        for index, ch in sorted(CHANNEL_MAP.items(), key=lambda x: (x[1].category.name, x[1].label)):
            channels.append({
                "index": ch.index,
                "name": ch.name,
                "label": ch.label,
                "unit": ch.unit,
                "category": ch.category.name,
                "min_val": ch.min_val,
                "max_val": ch.max_val,
                "value_b_name": ch.value_b_name,
                "value_b_label": ch.value_b_label,
            })
        return {"total": len(channels), "channels": channels}
