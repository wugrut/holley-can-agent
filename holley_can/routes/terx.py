"""
Terminator X .terx calibration load/upload/export/download routes.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from ..security import sanitize_upload_filename, validate_allowed_path

logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    ve_optimizer = ctx.ve_optimizer
    matrix_with_context = ctx.matrix_with_context
    extra_allowed_dirs = ctx.extra_allowed_dirs

    # â”€â”€ Terminator X .terx Calibration Reverse Engineering API â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @app.get("/api/terx/discover")
    async def discover_terx_endpoint():
        """Scans Desktop, Documents/Holley, and configured folders for Terminator X .terx files."""
        from ..terx_parser import TerxCalibration, discover_terx_files

        def _scan() -> list[dict]:
            found_paths = discover_terx_files()
            cals_out = []
            for p in found_paths[:40]:
                try:
                    cal = TerxCalibration.from_file(p)
                    cals_out.append({
                        "path": str(p),
                        "filename": p.name,
                        "folder": str(p.parent),
                        "filesize_bytes": p.stat().st_size,
                        "mtime": p.stat().st_mtime,
                        "checksum_verified": cal.checksum_verified,
                        "crc": f"0x{cal.stored_crc:08X}",
                        "tune_comment": cal.tune_comment,
                        "wizard_version": cal.wizard_version,
                    })
                except Exception as e:
                    logger.debug("Failed to inspect %s: %s", p, e)
                    cals_out.append({
                        "path": str(p),
                        "filename": p.name,
                        "folder": str(p.parent),
                        "filesize_bytes": p.stat().st_size,
                        "mtime": p.stat().st_mtime,
                        "checksum_verified": False,
                        "error": str(e),
                    })
            return cals_out

        cals_out = await asyncio.to_thread(_scan)
        return {
            "status": "success",
            "count": len(cals_out),
            "calibrations": cals_out,
            "active_tune": getattr(ve_optimizer, "loaded_terx_path", None),
        }

    @app.post("/api/terx/load")
    async def load_terx_endpoint(payload: Optional[dict] = None):
        """Loads a chosen local .terx tune file directly into the optimizer as the active base tune."""
        file_path = (payload or {}).get("path")
        if not file_path:
            return {"status": "error", "message": "Missing file path"}

        validated = validate_allowed_path(file_path, (".terx",), extra_allowed_dirs)
        try:
            cal = ve_optimizer.load_terx_tune(validated)
            return {
                "status": "success",
                "message": f"Successfully loaded calibration: {validated.name}",
                "calibration": cal.to_dict(),
                "matrix": matrix_with_context(),
            }
        except Exception as e:
            logger.error("Failed to load .terx tune %s: %s", validated, e)
            return {"status": "error", "message": str(e)}

    @app.post("/api/terx/upload")
    async def upload_terx_endpoint(file: UploadFile = File(...)):
        """Uploads a .terx calibration directly from the web browser and activates it."""
        safe_name = sanitize_upload_filename(file.filename, (".terx",))
        upload_dir = Path("./data/calibrations")
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = upload_dir / safe_name
        content = await file.read()
        dest_path.write_bytes(content)

        try:
            cal = ve_optimizer.load_terx_tune(dest_path)
            return {
                "status": "success",
                "filename": safe_name,
                "path": str(dest_path),
                "calibration": cal.to_dict(),
                "matrix": matrix_with_context(),
            }
        except Exception as e:
            logger.error("Failed to parse uploaded .terx: %s", e)
            return {"status": "error", "message": str(e)}

    @app.post("/api/terx/export")
    async def export_terx_endpoint(payload: Optional[dict] = None):
        """
        Exports the Copilot's recommended VE table into a new, valid .terx file with verified CRC.
        Saves as a new revision (e.g. <tune>_copilot_v1.terx), never overwriting the original.
        """
        source_path = (payload or {}).get("source_path") or getattr(ve_optimizer, "loaded_terx_path", None)
        include_learn = (payload or {}).get("include_learn", True)
        boost_safety_extrapolate = bool((payload or {}).get("boost_safety_extrapolate", False))
        apply_knock_spark_pull = bool((payload or {}).get("apply_knock_spark_pull", False))

        if not source_path:
            # Fallback to discovering the latest calibration file
            from ..terx_parser import discover_terx_files
            found = discover_terx_files()
            if found:
                source_path = str(found[0])
            else:
                return {"status": "error", "message": "No base .terx file loaded or found to clone from."}

        try:
            src_p = Path(source_path)
            export_dir = src_p.parent
            base_stem = src_p.stem
            # Version naming
            rev_idx = 1
            while True:
                out_name = f"{base_stem}_copilot_v{rev_idx}.terx"
                out_p = export_dir / out_name
                if not out_p.exists():
                    break
                rev_idx += 1

            cal = ve_optimizer.export_to_terx(
                out_p,
                source_path=src_p,
                include_learn=include_learn,
                boost_safety_extrapolate=boost_safety_extrapolate,
                apply_knock_spark_pull=apply_knock_spark_pull,
            )
            spark_patched = bool(getattr(ve_optimizer, "last_export_spark_patched", False))
            knock_pulled = int(getattr(ve_optimizer, "last_export_knock_pulled", 0))
            return {
                "status": "success",
                "message": (
                    f"Exported verified calibration to {out_name}"
                    + (f" (+ {knock_pulled} knock spark pulls applied)" if spark_patched else "")
                ),
                "output_filename": out_name,
                "output_path": str(out_p),
                "crc": f"0x{cal.stored_crc:08X}",
                "checksum_verified": cal.checksum_verified,
                "spark_patched": spark_patched,
                "knock_cells_pulled": knock_pulled,
                "download_url": f"/api/terx/download?path={out_p.as_posix()}",
            }
        except Exception as e:
            logger.error("Failed to export .terx tune: %s", e)
            return {"status": "error", "message": str(e)}

    @app.get("/api/terx/download")
    async def download_terx_endpoint(path: str = Query(..., description="Path to .terx file")):
        """Streams a .terx binary calibration to the browser for download."""
        from fastapi.responses import FileResponse
        p = validate_allowed_path(path, (".terx",), extra_allowed_dirs)
        if not p.exists():
            raise HTTPException(status_code=404, detail="Calibration file not found.")
        return FileResponse(
            path=str(p),
            media_type="application/octet-stream",
            filename=p.name,
        )
