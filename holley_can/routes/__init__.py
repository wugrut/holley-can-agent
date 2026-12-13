"""
holley_can.routes — FastAPI route modules. Each module exposes register(app, ctx).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List

from fastapi import FastAPI


@dataclass
class ApiContext:
    """Shared services handed to every route module."""
    listener: Any
    storage: Any
    broadcaster: Any
    alert_engine: Any
    ve_optimizer: Any
    pull_detector: Any
    gemini_agent: Any
    handoff_watcher: Any
    matrix_with_context: Callable[..., dict]
    extra_allowed_dirs: List[str]
    export_dirs: List[str]
    static_dir: Path


def register_all(app: FastAPI, ctx: ApiContext) -> None:
    from . import copilot, hardware, optimizer, profile, session_log, startup, telemetry, terx, websocket

    for module in (telemetry, hardware, optimizer, terx, startup, profile, session_log, copilot, websocket):
        module.register(app, ctx)
