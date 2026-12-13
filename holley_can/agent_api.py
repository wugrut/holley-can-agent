"""
agent_api.py â€” FastAPI REST + WebSocket interface for the Holley CAN Agent.

Exposes live ECU data, historical queries, alert status, and discovery
info via REST endpoints. Streams real-time updates to the web dashboard
via WebSocket.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .alerts import Alert, AlertEngine
from .paths import set_configured_dirs
from .routes import ApiContext, register_all
from .gemini_agent import GeminiAgent
from .listener import CANListener
from .protocol import DecodedFrame, decode_sensor_status_flags
from .storage import TimeSeriesStorage
from .tune_optimizer import (
    AutoHandoffWatcher,
    PostPullDetector,
    VETableOptimizer,
    compare_scorecards,
)

logger = logging.getLogger(__name__)

# Directory for static files (dashboard)
if getattr(sys, "frozen", False):
    import os
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    STATIC_DIR = Path(base_dir) / "holley_can" / "static"
    if not STATIC_DIR.exists():
        STATIC_DIR = Path(sys.executable).parent / "holley_can" / "static"
else:
    STATIC_DIR = Path(__file__).parent / "static"


class DashboardBroadcaster:
    """
    Manages WebSocket connections and broadcasts live data.

    Throttles updates to a configurable interval to avoid flooding
    slow clients (phones on WiFi).
    """

    def __init__(self, update_rate_ms: int = 50):
        self.connections: list[WebSocket] = []
        self.update_interval = update_rate_ms / 1000.0
        self._last_broadcast = 0.0
        self._pending_data: dict[str, Any] = {}
        self._pending_alerts: list[dict] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.connections.append(ws)
        logger.info("Dashboard client connected (%d total)", len(self.connections))

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.connections:
            self.connections.remove(ws)
        logger.info("Dashboard client disconnected (%d remaining)", len(self.connections))

    async def on_frame(self, frame: DecodedFrame) -> None:
        """Buffer frame data for next broadcast cycle."""
        self._pending_data[frame.name] = {
            "name": frame.name,
            "label": frame.label,
            "unit": frame.unit,
            "value": round(frame.value_a, 3),
            "value_b": round(frame.value_b, 3),
            "circuit_fault": decode_sensor_status_flags(frame.value_b) if frame.value_b else {"healthy": True},
            "timestamp": frame.timestamp,
        }

        # Throttled broadcast
        now = time.time()
        if (now - self._last_broadcast) >= self.update_interval:
            await self._broadcast()
            self._last_broadcast = now

    async def on_alert(self, alert: Alert) -> None:
        """Queue an alert for broadcast."""
        self._pending_alerts.append(alert.to_dict())
        await self._broadcast()

    async def _broadcast(self) -> None:
        """Send buffered data to all connected WebSocket clients."""
        if not self.connections:
            self._pending_data.clear()
            self._pending_alerts.clear()
            return

        message = json.dumps({
            "type": "update",
            "channels": self._pending_data,
            "alerts": self._pending_alerts,
            "timestamp": time.time(),
        })

        self._pending_data = {}
        self._pending_alerts = []

        dead: list[WebSocket] = []
        for ws in self.connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(ws)


def create_app(
    listener: CANListener,
    storage: TimeSeriesStorage,
    broadcaster: DashboardBroadcaster,
    alert_engine: Optional[AlertEngine] = None,
    cors_origins: list[str] | None = None,
    app_config: Optional[dict[str, Any]] = None,
) -> FastAPI:
    cfg = app_config or {}
    vehicle_cfg = cfg.get("vehicle") or None
    paths_cfg = cfg.get("paths") or {}
    ai_cfg = cfg.get("ai") or {}

    export_dirs = paths_cfg.get("export_dirs") or ["."]
    watch_dirs = list(paths_cfg.get("watch_dirs") or [])
    extra_allowed_dirs = list(export_dirs) + watch_dirs
    if paths_cfg.get("mirror_log_dir"):
        extra_allowed_dirs.append(paths_cfg["mirror_log_dir"])
    # Datalog/.terx discovery honors configured watch directories (no hardcoded drive letters)
    set_configured_dirs(watch_dirs)

    ve_optimizer = VETableOptimizer(vehicle_spec=vehicle_cfg)
    pull_detector = PostPullDetector(vehicle_spec=vehicle_cfg)
    gemini_agent = GeminiAgent(
        ve_optimizer=ve_optimizer,
        pull_detector=pull_detector,
        alert_engine=alert_engine,
        model_name=str(ai_cfg.get("model") or "gemini-4-hydrogen"),
        vehicle_spec=vehicle_cfg,
        max_history_turns=int(ai_cfg.get("max_history_turns") or 12),
        temperature=float(ai_cfg.get("temperature", 0.2)),
    )

    def matrix_with_context(include_learn: bool = True, boost_safety_extrapolate: bool = False) -> dict:
        """VE matrix plus latest pull scorecard, safety alerts and pull-to-pull comparison."""
        payload = ve_optimizer.get_matrix_payload(
            include_learn=include_learn,
            boost_safety_extrapolate=boost_safety_extrapolate,
        )
        cards = pull_detector.recent_scorecards  # newest first
        latest = cards[0] if cards else None
        payload["scorecards"] = cards
        payload["latest_scorecard"] = latest
        payload["safety_alerts"] = latest.get("safety_alerts", []) if latest else []
        payload["safety_level"] = latest.get("safety_level", "info") if latest else "info"
        payload["pull_comparison"] = compare_scorecards(cards[0], cards[1]) if len(cards) >= 2 else None
        return payload

    async def _on_auto_event(event: Dict[str, Any]):
        """Zero-touch handler triggered when a Holley datalog or tune file is saved."""
        event_type = event.get("type")
        if event_type == "datalog_auto_ingested":
            log_name = event.get("log_name", "datalog")
            log_path = event.get("path")
            scorecard = event.get("scorecard")

            # 1. Sync fresh 16x16 VE Table to disk for Ctrl+V
            try:
                tsv = ve_optimizer.export_holley_tsv(include_learn=True)
                for export_dir in export_dirs:
                    export_target = Path(export_dir)
                    if export_target.exists():
                        (export_target / "COPY 16x16 VE TABLE (CTRL+V)").write_text(tsv, encoding="utf-8")
                        (export_target / "COPY 16x16 VE TABLE (CTRL+V).txt").write_text(tsv, encoding="utf-8")
            except Exception as e:
                logger.debug("Auto-export clipboard file error: %s", e)

            # 2. Trigger automated Gemini run evaluation
            gemini_answer = None
            try:
                prompt = (
                    f"AUTOMATED POST-PULL AUDIT: A new Holley datalog '{log_name}' was just saved by the tuner.\n"
                )
                if scorecard:
                    prompt += (
                        f"â€¢ Peak Boost: {scorecard.get('peak_boost_psig', 0):.1f} PSI @ {scorecard.get('peak_rpm', 0):.0f} RPM\n"
                        f"â€¢ Average AFR: {scorecard.get('avg_afr', 0):.2f} vs Target {scorecard.get('target_afr', 0):.2f} (Error: {scorecard.get('afr_error', 0):+.2f})\n"
                        f"• Minimum Fuel Pressure: {scorecard.get('min_fuel_pressure_psi', 0):.1f} PSI (effective rail differential: {scorecard.get('min_differential_fuel_psi', 0):.1f} PSI vs {ve_optimizer.base_fuel_psi:.0f} PSI base target)\n"
                        f"â€¢ Max Injector Duty Cycle: {scorecard.get('max_injector_duty_pct', 0):.1f}%\n"
                    )
                    for a in scorecard.get("safety_alerts", []):
                        prompt += f"â€¢ SAFETY ALERT ({a['level'].upper()}): {a['message']}\n"
                prompt += (
                    "Audit this run: confirm if 1:1 boost-referenced fuel pressure held safe, "
                    "summarize wideband tracking, and give 2-3 specific tuning takeaways for the next pass."
                )
                gemini_res = await gemini_agent.ask(
                    question=prompt,
                    datalog_path=log_path,
                )
                gemini_answer = gemini_res.get("answer")
            except Exception as e:
                logger.warning("Auto Gemini evaluation error: %s", e)

            # 3. Broadcast to all open WebSocket clients
            matrix_payload = matrix_with_context(include_learn=True)
            auto_msg = json.dumps({
                "type": "auto_pull_analyzed",
                "log_name": log_name,
                "scorecard": scorecard,
                "safety_alerts": matrix_payload["safety_alerts"],
                "safety_level": matrix_payload["safety_level"],
                "gemini_answer": gemini_answer,
                "matrix": matrix_payload,
                "timestamp": time.time(),
            })
            for ws in list(broadcaster.connections):
                try:
                    await ws.send_text(auto_msg)
                except Exception:
                    pass

        elif event_type == "tune_auto_detected":
            tune_name = event.get("tune_name", "tune")
            tune_path = event.get("path")
            gemini_answer = None
            try:
                spec = gemini_agent.vehicle_spec
                limits = spec.get("limits", {})
                prompt = (
                    f"AUTOMATED CALIBRATION AUDIT: A Holley tune file '{tune_name}' was just updated or loaded.\n"
                    f"Audit this calibration against the configured vehicle profile ({spec.get('vehicle', 'Holley Terminator X')}, "
                    f"{spec.get('engine', 'EFI engine')}, {limits.get('base_fuel_psi', 58.0):.0f} PSI base rail, "
                    f"boost limit {limits.get('pump_blend_boost_cut_psi', 17.0):.0f} PSI, redline {limits.get('max_rpm', 6800):.0f} RPM). "
                    f"Highlight any critical safety settings or table limits the tuner should verify."
                )
                gemini_res = await gemini_agent.ask(question=prompt)
                gemini_answer = gemini_res.get("answer")
            except Exception as e:
                logger.debug("Tune auto-audit error: %s", e)

            auto_msg = json.dumps({
                "type": "auto_tune_detected",
                "tune_name": tune_name,
                "path": tune_path,
                "gemini_answer": gemini_answer,
                "timestamp": time.time(),
            })
            for ws in list(broadcaster.connections):
                try:
                    await ws.send_text(auto_msg)
                except Exception:
                    pass

    handoff_watcher = AutoHandoffWatcher(
        listener=listener,
        ve_optimizer=ve_optimizer,
        pull_detector=pull_detector,
        on_event_callback=_on_auto_event,
        preload_latest=bool(paths_cfg.get("preload_latest_datalog", False)),
    )
    _last_opt_sample_ts = 0.0

    async def _on_optimizer_frame(frame: DecodedFrame) -> None:
        nonlocal _last_opt_sample_ts
        now = time.time()
        # Sample into VE optimizer and Post-Pull detector at ~10 Hz when RPM arrives
        if frame.name == "rpm" and (now - _last_opt_sample_ts) >= 0.1:
            _last_opt_sample_ts = now
            snap_raw = listener.get_live_snapshot()
            flat = {k: float(v.get("value", 0.0)) for k, v in snap_raw.items() if isinstance(v, dict)}
            if flat.get("rpm", 0.0) > 400.0:
                ve_optimizer.last_source = f"Live ({listener.interface})"
                ve_optimizer.ingest_row(flat)
                scorecard = pull_detector.on_snapshot(flat)
                if scorecard:
                    broadcaster._pending_alerts.append({
                        "severity": scorecard["severity"],
                        "alert_type": "post_pull_scorecard",
                        "channel": "rpm",
                        "message": f"ðŸ {scorecard['verdict']}",
                        "value": scorecard["peak_rpm"],
                        "threshold": 0.0,
                        "timestamp": scorecard["timestamp"],
                    })

    listener.subscribe(_on_optimizer_frame)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        await storage.initialize()
        if not getattr(listener, "_running", False):
            try:
                await listener.start()
            except Exception as e:
                logger.warning(
                    "Could not auto-start CAN listener on boot: %s. Auto-Handoff Watcher active.", e
                )
        await handoff_watcher.start()

        # Start periodic WebSocket heartbeat task (1 Hz) to prevent watchdog timeout on idle bus
        async def _heartbeat_loop():
            while True:
                try:
                    await asyncio.sleep(1.0)
                    if broadcaster.connections:
                        hb_msg = json.dumps({
                            "type": "heartbeat",
                            "stats": listener.stats,
                            "ecu_serial": listener.ecu_serial,
                            "timestamp": time.time(),
                        })
                        dead = []
                        for ws in list(broadcaster.connections):
                            try:
                                await ws.send_text(hb_msg)
                            except Exception:
                                dead.append(ws)
                        for ws in dead:
                            broadcaster.disconnect(ws)
                except asyncio.CancelledError:
                    break
                except Exception as hb_err:
                    logger.debug("Heartbeat error: %s", hb_err)

        heartbeat_task = asyncio.create_task(_heartbeat_loop())
        yield
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        await handoff_watcher.stop()
        try:
            ve_optimizer.save_state()
        except Exception as e:
            logger.debug("VE autosave on shutdown skipped: %s", e)
        if getattr(listener, "_running", False):
            try:
                await listener.stop()
            except Exception:
                pass
        try:
            await storage.close()
        except Exception as e:
            logger.debug("Storage close error on shutdown: %s", e)

    app = FastAPI(
        title="Holley CAN Agent",
        description="Agentic ECU monitoring interface for the Holley Terminator X Max",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS for local network access (never combine wildcard origin with allow_credentials=True)
    resolved_origins = cors_origins or ["http://127.0.0.1:8420", "http://localhost:8420", "http://localhost:5173"]
    allow_creds = "*" not in resolved_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_origins,
        allow_credentials=allow_creds,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Optional LAN token guard for non-loopback mutating requests
    lan_token = (cfg.get("api") or {}).get("lan_token") or os.environ.get("HOLLEY_API_TOKEN")
    if lan_token:
        from fastapi import Request
        from fastapi.responses import JSONResponse

        @app.middleware("http")
        async def _lan_token_guard(request: Request, call_next):
            if request.method in ("POST", "PUT", "DELETE", "PATCH"):
                client_host = request.client.host if request.client else ""
                if client_host not in ("127.0.0.1", "::1", "localhost", "testclient"):
                    if request.headers.get("X-API-Token") != str(lan_token):
                        return JSONResponse({"detail": "Invalid or missing X-API-Token"}, status_code=401)
            return await call_next(request)

    # Serve static files (dashboard)
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    ctx = ApiContext(
        listener=listener,
        storage=storage,
        broadcaster=broadcaster,
        alert_engine=alert_engine,
        ve_optimizer=ve_optimizer,
        pull_detector=pull_detector,
        gemini_agent=gemini_agent,
        handoff_watcher=handoff_watcher,
        matrix_with_context=matrix_with_context,
        extra_allowed_dirs=extra_allowed_dirs,
        export_dirs=export_dirs,
        static_dir=STATIC_DIR,
    )
    app.state.extra_allowed_dirs = extra_allowed_dirs
    app.state.watch_dirs = watch_dirs
    register_all(app, ctx)

    return app
