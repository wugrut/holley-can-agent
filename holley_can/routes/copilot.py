"""
AI Copilot (Gemini) conversation, model, key, and status routes.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException

from ..gemini_agent import GENAI_AVAILABLE

logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    listener = ctx.listener
    alert_engine = ctx.alert_engine
    gemini_agent = ctx.gemini_agent

    # ── AI Copilot ("Ask Your Engine" powered by Gemini 2.5) ─────────────

    @app.post("/api/copilot/ask")
    async def copilot_ask(payload: dict):
        """Processes conversational queries using Gemini 2.5 with grounded EFI tools."""
        question = payload.get("question", "").strip()
        if not question:
            return {"error": "Question cannot be empty."}

        api_key = payload.get("api_key")
        if api_key:
            gemini_agent.set_api_key(api_key)

        snapshot = listener.get_live_snapshot()
        active_alerts = alert_engine.get_active_alerts() if alert_engine else []
        datalog_path = payload.get("datalog_path")

        return await gemini_agent.ask(
            question=question,
            live_snapshot=snapshot,
            active_alerts=active_alerts,
            datalog_path=datalog_path,
        )

    @app.post("/api/copilot/set_key")
    async def copilot_set_key(payload: dict):
        """Dynamically sets or updates the Gemini API key."""
        api_key = payload.get("api_key", "").strip()
        success = gemini_agent.set_api_key(api_key)
        return {
            "status": "success" if success else "error",
            "gemini_active": gemini_agent.is_gemini_active,
            "model": gemini_agent.model_name,
        }

    @app.post("/api/copilot/set_model")
    async def copilot_set_model(payload: dict):
        """Dynamically updates the active Gemini model (e.g. gemini-2.5-flash, gemini-2.5-pro)."""
        model = str((payload or {}).get("model", "")).strip()
        if not model:
            raise HTTPException(status_code=400, detail="Missing model name.")
        updated = gemini_agent.set_model(model)
        return {
            "status": "success",
            "model": updated,
            "gemini_active": gemini_agent.is_gemini_active,
        }

    @app.post("/api/copilot/reset_chat")
    async def copilot_reset_chat():
        """Clears multi-turn Gemini conversation history."""
        cleared = gemini_agent.clear_history()
        return {
            "status": "success",
            "cleared_messages": cleared,
            "history_turns": gemini_agent.history_length // 2,
        }

    @app.get("/api/copilot/status")
    async def copilot_status():
        """Returns current Gemini AI status, model, and conversation state."""
        return {
            "gemini_active": gemini_agent.is_gemini_active,
            "model": gemini_agent.model_name,
            "genai_installed": GENAI_AVAILABLE,
            "has_api_key": bool(gemini_agent._api_key),
            "history_turns": gemini_agent.history_length // 2,
            "vehicle": gemini_agent.vehicle_spec.get("vehicle"),
        }

    @app.get("/api/copilot/suggestions")
    async def copilot_suggestions():
        """Returns recommended questions for quick chip prompts."""
        return {
            "suggestions": [
                "Audit my fuel pressure: is it rising 1:1 with boost to 58 PSI base?",
                "Analyze my last WOT datalog pull and check AFR safety margin",
                "Generate a 16x16 VE table correction with learn trims folded in",
                "Why is my idle hunting or surging around 900 RPM?",
                "Check transbrake staging stability (3000-3200 RPM @ 0-5° BTDC)",
                "Did the 4L80E converter slip excessively under boost?",
            ]
        }
