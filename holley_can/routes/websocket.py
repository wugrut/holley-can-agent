"""
Real-time dashboard WebSocket route.
"""

from __future__ import annotations

import json
import logging
import time

from fastapi import FastAPI, WebSocket, WebSocketDisconnect


logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    listener = ctx.listener
    broadcaster = ctx.broadcaster

    # ── WebSocket ───────────────────────────────────────────────────────

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        """WebSocket for real-time dashboard updates."""
        await broadcaster.connect(ws)
        try:
            # Send initial snapshot immediately
            await ws.send_text(json.dumps({
                "type": "init",
                "channels": listener.get_live_snapshot(),
                "discovery": listener.get_discovery_info(),
                "stats": listener.stats,
                "timestamp": time.time(),
            }))

            # Keep alive — client can send pings or requests
            while True:
                data = await ws.receive_text()
                if data == "ping":
                    await ws.send_text(json.dumps({"type": "pong"}))
                elif data == "snapshot":
                    await ws.send_text(json.dumps({
                        "type": "snapshot",
                        "channels": listener.get_live_snapshot(),
                        "stats": listener.stats,
                    }))
        except WebSocketDisconnect:
            broadcaster.disconnect(ws)
        except Exception as e:
            logger.error("WebSocket error: %s", e)
            broadcaster.disconnect(ws)
