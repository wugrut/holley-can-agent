"""
Vehicle Profile GET/POST routes — live in-memory synchronization across VETableOptimizer,
PostPullDetector, GeminiAgent, and AlertEngine, with optional persistence to config.yaml.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from fastapi import FastAPI
from pydantic import BaseModel, Field

from ..tuning.vehicle_physics import normalize_vehicle_spec

logger = logging.getLogger(__name__)


class VehicleProfileLimits(BaseModel):
    base_fuel_psi: float = Field(default=58.0, ge=25.0, le=95.0)
    standard_boost_min_psi: float = Field(default=8.0, ge=0.0, le=50.0)
    standard_boost_max_psi: float = Field(default=15.0, ge=0.0, le=60.0)
    pump_blend_boost_cut_psi: float = Field(default=17.0, ge=0.0, le=60.0)
    max_e85_boost_psi: float = Field(default=20.0, ge=0.0, le=65.0)
    max_rpm: float = Field(default=6800.0, ge=4000.0, le=10000.0)
    min_coolant_f: float = Field(default=160.0, ge=100.0, le=210.0)


class VehicleProfileUpdateRequest(BaseModel):
    vehicle: str = Field(default="Holley Terminator X / X MAX EFI", max_length=120)
    engine: str = Field(default="V8 / EFI Engine", max_length=120)
    camshaft: str = Field(default="Custom / Stock", max_length=120)
    turbo: str = Field(default="NA / Turbo / Supercharged", max_length=120)
    ignition: str = Field(default="Holley EFI Controlled Ignition", max_length=120)
    fuel_system: str = Field(default="58 PSI Base (1:1 Boost-Referenced)", max_length=160)
    transmission: str = Field(default="Manual / Electronic Automatic", max_length=120)
    rear_axle: str = Field(default="3.73:1", max_length=100)
    final_drive_ratio: float = Field(default=3.73, ge=2.0, le=6.0)
    tire_diameter_in: float = Field(default=26.0, ge=20.0, le=38.0)
    limits: VehicleProfileLimits = Field(default_factory=VehicleProfileLimits)
    save_to_config: bool = True


def _resolve_config_yaml_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "config.yaml"
    return Path.cwd() / "config.yaml"


def _persist_vehicle_to_config_yaml(vehicle_spec: Dict[str, Any]) -> Optional[str]:
    """Persist the updated vehicle: block into config.yaml without clobbering other sections."""
    cfg_path = _resolve_config_yaml_path()
    try:
        existing: Dict[str, Any] = {}
        if cfg_path.exists():
            loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        existing["vehicle"] = {
            "vehicle": vehicle_spec.get("vehicle"),
            "engine": vehicle_spec.get("engine"),
            "camshaft": vehicle_spec.get("camshaft"),
            "turbo": vehicle_spec.get("turbo"),
            "ignition": vehicle_spec.get("ignition"),
            "fuel_system": vehicle_spec.get("fuel_system"),
            "transmission": vehicle_spec.get("transmission"),
            "rear_axle": vehicle_spec.get("rear_axle"),
            "final_drive_ratio": vehicle_spec.get("final_drive_ratio"),
            "tire_diameter_in": vehicle_spec.get("tire_diameter_in"),
            "limits": dict(vehicle_spec.get("limits") or {}),
        }
        cfg_path.write_text(yaml.safe_dump(existing, sort_keys=False, allow_unicode=True), encoding="utf-8")
        return str(cfg_path)
    except Exception as exc:
        logger.warning("Could not persist vehicle profile to %s: %s", cfg_path, exc)
        return None


def apply_vehicle_profile_live(
    ctx: Any,
    profile_updates: Dict[str, Any],
    persist_yaml: bool = False,
) -> Dict[str, Any]:
    """
    Merge and apply vehicle profile updates across VETableOptimizer, PostPullDetector,
    GeminiAgent, and AlertEngine in real time.
    """
    current = dict(getattr(ctx.ve_optimizer, "vehicle_spec", {}) or {})
    merged_limits = dict(current.get("limits") or {})
    merged_limits.update(profile_updates.get("limits") or {})
    merged = {**current, **{k: v for k, v in profile_updates.items() if k != "limits"}, "limits": merged_limits}
    normalized = normalize_vehicle_spec(merged)

    if hasattr(ctx.ve_optimizer, "update_vehicle_spec"):
        ctx.ve_optimizer.update_vehicle_spec(normalized)
    if ctx.pull_detector is not None and hasattr(ctx.pull_detector, "update_vehicle_spec"):
        ctx.pull_detector.update_vehicle_spec(normalized)
    if ctx.gemini_agent is not None and hasattr(ctx.gemini_agent, "update_vehicle_spec"):
        ctx.gemini_agent.update_vehicle_spec(normalized)
    if ctx.alert_engine is not None and hasattr(ctx.alert_engine, "config"):
        boost_cut = float(normalized.get("limits", {}).get("pump_blend_boost_cut_psi", 17.0))
        ctx.alert_engine.config.overboost_map_kpa = round(101.325 + max(2.0, boost_cut) * 6.89476, 1)

    saved_path = _persist_vehicle_to_config_yaml(normalized) if persist_yaml else None
    return {
        "profile": normalized,
        "saved_config_path": saved_path,
    }


def register(app: FastAPI, ctx) -> None:
    @app.get("/api/profile")
    async def get_vehicle_profile():
        """Return the active vehicle profile used by VE Optimizer, Post-Pull, Alerts, and Gemini."""
        spec = normalize_vehicle_spec(getattr(ctx.ve_optimizer, "vehicle_spec", None))
        return {
            "status": "success",
            "profile": spec,
            "config_path": str(_resolve_config_yaml_path()),
        }

    @app.post("/api/profile")
    async def update_vehicle_profile(payload: VehicleProfileUpdateRequest):
        """Update the active vehicle profile live across all services and optionally save to config.yaml."""
        data = payload.model_dump(exclude={"save_to_config"})
        res = apply_vehicle_profile_live(ctx, data, persist_yaml=payload.save_to_config)
        return {
            "status": "success",
            "message": (
                f"Updated vehicle profile to '{res['profile']['vehicle']}'"
                + (f" and saved to {res['saved_config_path']}" if res["saved_config_path"] else " (in-memory)")
            ),
            "profile": res["profile"],
            "saved_config_path": res["saved_config_path"],
            "matrix": ctx.matrix_with_context(include_learn=True),
        }
