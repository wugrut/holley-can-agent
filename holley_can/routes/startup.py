"""
Startup Base Tune Generator API routes.

Generates safe-to-start Holley Terminator X / X MAX base tables, loads them directly into
Tuning Studio, patches them cleanly into a base .terx file (with verified CRC-32), and
exports a printable HTML startup build sheet.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ..security import validate_allowed_path
from ..terx_parser import TerxCalibration, discover_terx_files
from ..tuning.startup_builder import (
    STARTER_PRESETS,
    generate_startup_tune,
    render_startup_guide_html,
    resample_2d_table,
)

logger = logging.getLogger(__name__)


class StartupBuildRequest(BaseModel):
    build_name: str = Field(default="New Terminator X Build", max_length=100)
    engine_family: str = "ls_gen3_4"
    cylinders: int = Field(default=8, ge=4, le=12)
    displacement_cid: float = Field(default=325.0, ge=60.0, le=750.0)
    compression_ratio: float = Field(default=9.5, ge=7.0, le=14.5)
    head_material: str = "aluminum"
    cam_profile: str = "mild_street"
    redline_rpm: int = Field(default=6500, ge=4800, le=8800)
    aspiration: str = "na"
    target_boost_psi: float = Field(default=0.0, ge=0.0, le=40.0)
    intercooler: str = "air_to_air"
    map_sensor_bar: float = Field(default=1.0, ge=1.0, le=5.0)
    fuel_type: str = "pump_93"
    injector_lb_hr: float = Field(default=42.0, ge=14.0, le=260.0)
    injector_rated_psi: float = Field(default=43.5, ge=30.0, le=75.0)
    base_fuel_psi: float = Field(default=58.0, ge=30.0, le=85.0)
    boost_referenced_fpr: bool = True
    ignition_trigger: str = "ls_24x"
    transmission: str = "4l80e"
    converter_stall_rpm: int = Field(default=2800, ge=1600, le=5800)
    rear_gear: float = Field(default=3.55, ge=2.4, le=5.5)
    tire_diameter_in: float = Field(default=27.0, ge=22.0, le=36.0)


class StartupPatchTerxRequest(StartupBuildRequest):
    source_path: Optional[str] = None
    update_fuel_axes: bool = False
    patch_spark: bool = True


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()
    return slug[:48] or "startup_tune"


def register(app: FastAPI, ctx) -> None:
    ve_optimizer = ctx.ve_optimizer
    matrix_with_context = ctx.matrix_with_context
    extra_allowed_dirs = ctx.extra_allowed_dirs

    @app.get("/api/startup/presets")
    async def get_startup_presets():
        """Return starter build templates for common Terminator X / X MAX swaps."""
        return {"status": "success", "presets": STARTER_PRESETS}

    @app.post("/api/startup/generate")
    async def generate_startup_endpoint(payload: StartupBuildRequest):
        """Generate physics-derived safe-start Fuel VE, Base Spark, Target AFR & setup checklist."""
        return generate_startup_tune(payload.model_dump())

    @app.post("/api/startup/apply_studio")
    async def apply_startup_to_studio(payload: StartupBuildRequest):
        """Load the generated startup baseline into Tuning Studio and sync active vehicle profile."""
        from .profile import apply_vehicle_profile_live

        result = generate_startup_tune(payload.model_dump())
        spec = result["spec"]
        summary = result["summary"]
        is_boosted = spec["aspiration"] != "na" and float(spec["target_boost_psi"]) > 0.5
        boost_cut = round(float(spec["target_boost_psi"]) + 3.0, 1) if is_boosted else 2.0

        apply_vehicle_profile_live(
            ctx,
            {
                "vehicle": spec["build_name"],
                "engine": f"{summary['engine_label']} ({spec['displacement_cid']:.0f} CID, {spec['compression_ratio']:.1f}:1 CR)",
                "camshaft": summary["cam_label"],
                "turbo": (
                    f"{spec['aspiration']} @ {spec['target_boost_psi']:.0f} PSI ({spec['map_sensor_bar']:.0f}-Bar MAP)"
                    if is_boosted
                    else "Naturally Aspirated"
                ),
                "fuel_system": (
                    f"{spec['base_fuel_psi']:.1f} PSI Base ({'1:1 Boost-Ref' if spec['boost_referenced_fpr'] else 'Fixed'}) "
                    f"+ {spec['injector_lb_hr']:.0f} lb/hr • {summary['fuel_label']}"
                ),
                "transmission": result["transmission_baseline"]["type"],
                "rear_axle": f"{spec['rear_gear']:.2f}:1",
                "final_drive_ratio": float(spec["rear_gear"]),
                "tire_diameter_in": float(spec["tire_diameter_in"]),
                "limits": {
                    "base_fuel_psi": float(spec["base_fuel_psi"]),
                    "standard_boost_min_psi": round(max(0.0, float(spec["target_boost_psi"]) - 4.0), 1),
                    "standard_boost_max_psi": float(spec["target_boost_psi"]),
                    "pump_blend_boost_cut_psi": boost_cut,
                    "max_e85_boost_psi": round(boost_cut + 4.0, 1) if is_boosted else 2.0,
                    "max_rpm": float(spec["redline_rpm"]),
                },
            },
            persist_yaml=False,
        )

        ve_optimizer.load_startup_baseline(
            map_axis=result["map_axis_asc"],
            rpm_axis=result["rpm_axis"],
            ve_table=result["ve_table_asc"],
            spark_table=result["spark_table_asc"],
            label=spec["build_name"],
            base_fuel_psi=spec["base_fuel_psi"],
        )
        return {
            "status": "success",
            "message": f"Loaded startup baseline '{spec['build_name']}' into Tuning Studio and synced vehicle profile.",
            "startup": result,
            "matrix": matrix_with_context(include_learn=True),
        }

    @app.post("/api/startup/patch_terx")
    async def patch_startup_into_terx(payload: StartupPatchTerxRequest):
        """
        Clone a Terminator X Wizard .terx file, patch the generated safe-start Fuel VE and
        Base Spark tables onto it, recompute CRC-32, and save as a new revision file.
        """
        result = generate_startup_tune(payload.model_dump())
        source_path = payload.source_path or getattr(ve_optimizer, "loaded_terx_path", None)

        if not source_path:
            found = discover_terx_files()
            if found:
                source_path = str(found[0])
            else:
                return {
                    "status": "error",
                    "message": (
                        "No base .terx file is loaded or discovered. Create a quick base wizard file "
                        "in Holley Terminator X V3 (or load any .terx) first, OR use 'Copy VE/Spark (Ctrl+V)' "
                        "to paste directly into Terminator X."
                    ),
                }

        validated_src = validate_allowed_path(source_path, (".terx",), extra_allowed_dirs)
        try:
            cal = TerxCalibration.from_file(validated_src)
            src_map = [float(x) for x in result["map_axis_asc"]]
            src_rpm = [float(x) for x in result["rpm_axis"]]

            if payload.update_fuel_axes:
                cal.update_fuel_axes(src_map, src_rpm)
                ve_to_write = result["ve_table_asc"]
                spark_dst_map, spark_dst_rpm = src_map, src_rpm
            else:
                dst_map = cal.map_axis if len(cal.map_axis) == 16 else src_map
                dst_rpm = cal.rpm_axis if len(cal.rpm_axis) == 16 else src_rpm
                ve_to_write = resample_2d_table(src_map, src_rpm, result["ve_table_asc"], dst_map, dst_rpm)
                spark_dst_map, spark_dst_rpm = dst_map, dst_rpm

            cal.update_ve_table(ve_to_write)

            spark_patched = False
            if payload.patch_spark and cal.base_spark_table is not None:
                spark_to_write = resample_2d_table(
                    src_map, src_rpm, result["spark_table_asc"], spark_dst_map, spark_dst_rpm
                )
                spark_patched = cal.update_spark_table(spark_to_write)

            export_dir = validated_src.parent
            base_stem = validated_src.stem
            rev_idx = 1
            while True:
                out_name = f"{base_stem}_startup_v{rev_idx}.terx"
                out_path = export_dir / out_name
                if not out_path.exists():
                    break
                rev_idx += 1

            cal.save(out_path)
            ve_optimizer.load_terx_tune(out_path)

            return {
                "status": "success",
                "message": (
                    f"Saved CRC-verified startup calibration to {out_name}"
                    + (" (Fuel VE + Base Spark patched)" if spark_patched else " (Fuel VE patched)")
                ),
                "output_filename": out_name,
                "output_path": str(out_path),
                "crc": f"0x{cal.stored_crc:08X}",
                "checksum_verified": cal.checksum_verified,
                "spark_patched": spark_patched,
                "download_url": f"/api/terx/download?path={out_path.as_posix()}",
                "matrix": matrix_with_context(include_learn=True),
            }
        except Exception as e:
            logger.error("Failed to patch startup tune into .terx: %s", e)
            return {"status": "error", "message": str(e)}

    @app.post("/api/startup/export_guide")
    async def export_startup_guide(payload: StartupBuildRequest):
        """Generate a downloadable, printable standalone HTML Startup Calibration Sheet."""
        result = generate_startup_tune(payload.model_dump())
        html_doc = render_startup_guide_html(result)
        filename = f"{_slugify(result['spec']['build_name'])}_startup_guide.html"
        return HTMLResponse(
            content=html_doc,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
