"""
Datalog discovery/analysis and 16x16 VE optimizer routes.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Query, UploadFile

from ..security import sanitize_upload_filename, validate_allowed_path

logger = logging.getLogger(__name__)


def register(app: FastAPI, ctx) -> None:
    listener = ctx.listener
    ve_optimizer = ctx.ve_optimizer
    pull_detector = ctx.pull_detector
    handoff_watcher = ctx.handoff_watcher
    matrix_with_context = ctx.matrix_with_context
    extra_allowed_dirs = ctx.extra_allowed_dirs

    # â”€â”€ Offline .DL / .DLZ Binary Datalog Discovery & Analysis API â”€â”€â”€â”€â”€â”€

    @app.get("/api/datalogs/discover")
    async def discover_datalogs():
        """Scans Documents/Holley for local .dl, .dlz, and .terx files."""
        from ..dl_parser import discover_local_holley_files
        return await asyncio.to_thread(discover_local_holley_files)

    @app.post("/api/datalogs/analyze")
    async def analyze_datalog_endpoint(payload: Optional[dict] = None):
        """
        Parses a Holley .dl or .dlz binary datalog, returns min/max/avg + WOT summary,
        and optionally injects its peak-RPM telemetry snapshot into the live dashboard.
        """
        from ..dl_parser import HolleyDatalogParser, discover_local_holley_files

        file_path = (payload or {}).get("path")
        inject_to_live = (payload or {}).get("inject_to_live", True)
        row_index = int((payload or {}).get("row_index", -1))

        if not file_path:
            found = await asyncio.to_thread(discover_local_holley_files)
            if not found["datalogs"]:
                return {"status": "error", "message": "No .dl or .dlz files found on disk."}
            file_path = found["datalogs"][0]["path"]
        else:
            file_path = str(validate_allowed_path(file_path, (".dl", ".dlz", ".csv"), extra_allowed_dirs))

        try:
            def _run_parse():
                parser = HolleyDatalogParser(file_path)
                summary = parser.summarize()
                ve_optimizer.ingest_datalog(file_path)
                frames = parser.to_decoded_frames(row_index=row_index) if inject_to_live else []
                return summary, frames

            summary, frames = await asyncio.to_thread(_run_parse)
            if inject_to_live and frames and hasattr(listener, "inject_decoded_frames"):
                await listener.inject_decoded_frames(frames)
                summary["injected_channels"] = len(frames)
            return {"status": "success", "summary": summary}
        except Exception as e:
            logger.error("Datalog analysis failed for %s: %s", file_path, e)
            return {"status": "error", "message": str(e)}

    # â”€â”€ AI Tune Optimizer (16x16 VE Matrix + Ctrl+V TSV + Post-Pull) â”€â”€â”€â”€

    @app.get("/api/optimizer/matrix")
    async def get_optimizer_matrix(
        include_learn: bool = Query(True, description="Whether to fold Fuel Learn % into Base VE recommendations"),
        boost_safety_extrapolate: bool = Query(False, description="Carry positive (add-fuel) trims upward into unvisited boost rows (>105 kPa)"),
    ):
        """Returns the 16x16 VE Hit & Correction Matrix, Holley TSV clipboard string, and Post-Pull scorecards."""
        payload = matrix_with_context(
            include_learn=include_learn,
            boost_safety_extrapolate=boost_safety_extrapolate,
        )
        payload["handoff_mode"] = handoff_watcher.handoff_mode
        payload["last_auto_ingested_log"] = handoff_watcher.last_auto_ingested_log
        return payload

    @app.post("/api/optimizer/ingest_datalog")
    async def optimizer_ingest_datalog(payload: Optional[dict] = None):
        """Loads a .dl or .dlz datalog (or latest log in Documents/Holley) into the 16x16 VE Optimizer."""
        from ..dl_parser import HolleyDatalogParser, discover_local_holley_files

        file_path = (payload or {}).get("path")
        if not file_path:
            found = await asyncio.to_thread(discover_local_holley_files)
            if not found["datalogs"]:
                return {"status": "error", "message": "No .dl or .dlz datalog files found in Documents/Holley."}
            file_path = found["datalogs"][0]["path"]
        else:
            file_path = str(validate_allowed_path(file_path, (".dl", ".dlz", ".csv"), extra_allowed_dirs))

        try:
            def _ingest():
                handoff_watcher._ingest_file(file_path)
                return HolleyDatalogParser(file_path).to_decoded_frames()

            frames = await asyncio.to_thread(_ingest)
            if hasattr(listener, "inject_decoded_frames"):
                await listener.inject_decoded_frames(frames)
            matrix = matrix_with_context()
            matrix["handoff_mode"] = handoff_watcher.handoff_mode
            return {"status": "success", "matrix": matrix}
        except Exception as e:
            logger.error("Optimizer datalog ingest error: %s", e)
            return {"status": "error", "message": str(e)}

    @app.post("/api/datalog/upload")
    async def upload_datalog(file: UploadFile = File(...)):
        """Uploads and analyzes a Holley .dl / .dlz / .csv datalog directly from the browser."""
        safe_name = sanitize_upload_filename(file.filename, (".dl", ".dlz", ".csv"))
        upload_dir = Path("./data/uploads")
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = upload_dir / safe_name
        content = await file.read()

        def _write_and_ingest():
            dest_path.write_bytes(content)
            from ..dl_parser import HolleyDatalogParser
            parser = HolleyDatalogParser(str(dest_path))
            summary = parser.summarize()
            handoff_watcher._ingest_file(str(dest_path))
            return summary

        try:
            summary = await asyncio.to_thread(_write_and_ingest)
            matrix = matrix_with_context()
            return {
                "status": "success",
                "filename": safe_name,
                "path": str(dest_path),
                "summary": summary,
                "matrix": matrix,
            }
        except Exception as e:
            logger.error("Failed to process uploaded datalog: %s", e)
            return {"status": "error", "message": str(e)}

    @app.post("/api/optimizer/reset")
    async def optimizer_reset():
        """Resets the 16x16 VE accumulator cells for a fresh tuning pass."""
        ve_optimizer.reset()
        pull_detector.recent_scorecards.clear()
        return {"status": "success", "matrix": matrix_with_context()}

    @app.post("/api/optimizer/smooth")
    async def optimizer_smooth(payload: Optional[dict] = None):
        """Apply Terminator X-style 2D neighbor smoothing to selected VE cells or full table."""
        body = payload or {}
        raw_cells = body.get("cells") or []
        cells = [(int(c[0]), int(c[1])) for c in raw_cells if isinstance(c, (list, tuple)) and len(c) == 2]
        strength = float(body.get("strength", 0.5))
        include_learn = bool(body.get("include_learn", True))
        boost_extrap = bool(body.get("boost_safety_extrapolate", False))
        ve_optimizer.smooth_ve_cells(
            cells_desc=cells or None,
            strength=strength,
            include_learn=include_learn,
            boost_safety_extrapolate=boost_extrap,
        )
        return {
            "status": "success",
            "matrix": matrix_with_context(
                include_learn=include_learn,
                boost_safety_extrapolate=boost_extrap,
            ),
        }

    @app.post("/api/optimizer/nudge")
    async def optimizer_nudge(payload: dict):
        """Nudge selected VE cells by a percentage delta (e.g. +1%, -1%, +2%, -2%)."""
        raw_cells = (payload or {}).get("cells") or []
        cells = [(int(c[0]), int(c[1])) for c in raw_cells if isinstance(c, (list, tuple)) and len(c) == 2]
        if not cells:
            return {"status": "error", "message": "Select one or more cells to nudge."}
        pct_delta = float((payload or {}).get("pct_delta", 0.0))
        include_learn = bool((payload or {}).get("include_learn", True))
        boost_extrap = bool((payload or {}).get("boost_safety_extrapolate", False))
        ve_optimizer.nudge_ve_cells(
            cells_desc=cells,
            pct_delta=pct_delta,
            include_learn=include_learn,
            boost_safety_extrapolate=boost_extrap,
        )
        return {
            "status": "success",
            "matrix": matrix_with_context(
                include_learn=include_learn,
                boost_safety_extrapolate=boost_extrap,
            ),
        }

    @app.post("/api/datalogs/replay_frames")
    async def datalog_replay_frames(payload: Optional[dict] = None):
        """Return downsampled timeline frames from a .dl/.dlz/.csv datalog for UI playback scrubbing."""
        from ..dl_parser import HolleyDatalogParser, discover_local_holley_files

        body = payload or {}
        file_path = body.get("path")
        max_frames = max(60, min(1200, int(body.get("max_frames", 500))))

        if not file_path:
            found = await asyncio.to_thread(discover_local_holley_files)
            if not found["datalogs"]:
                return {"status": "error", "message": "No .dl or .dlz datalog files found on disk."}
            file_path = found["datalogs"][0]["path"]
        else:
            file_path = str(validate_allowed_path(file_path, (".dl", ".dlz", ".csv"), extra_allowed_dirs))

        replay_keys = (
            "rpm",
            "map_kpa",
            "tps",
            "afr_avg",
            "afr_left",
            "afr_right",
            "target_afr",
            "closed_loop_comp",
            "current_learn",
            "fuel_pressure",
            "coolant_temp",
            "iat",
            "ignition_timing",
            "knock_retard",
            "oil_pressure",
            "battery_voltage",
            "vehicle_speed",
            "injector_duty",
            "iac_position",
            "trans_gear",
            "baro_kpa",
        )

        def _extract_frames():
            parser = HolleyDatalogParser(file_path)
            rows = parser.parse_rows()
            if not rows:
                return Path(file_path).name, 0, 0.0, []
            step = max(1, len(rows) // max_frames)
            t0 = float(rows[0].get("timestamp_s") or rows[0].get("timestamp") or 0.0)
            frames = []
            for i in range(0, len(rows), step):
                r = rows[i]
                t_val = float(r.get("timestamp_s") or r.get("timestamp") or (t0 + i * 0.05))
                ch = {}
                for k in replay_keys:
                    if k in r and r[k] is not None:
                        ch[k] = round(float(r[k]), 2)
                frames.append({"t": round(max(0.0, t_val - t0), 2), "channels": ch})
            duration = frames[-1]["t"] if frames else 0.0
            return Path(file_path).name, len(rows), duration, frames

        try:
            fname, total_rows, duration_s, frames = await asyncio.to_thread(_extract_frames)
            return {
                "status": "success",
                "filename": fname,
                "path": file_path,
                "total_rows": total_rows,
                "duration_s": duration_s,
                "frames": frames,
            }
        except Exception as e:
            logger.error("Failed to build replay frames for %s: %s", file_path, e)
            return {"status": "error", "message": str(e)}

    @app.get("/api/optimizer/history")
    async def optimizer_get_history():
        """Returns list of past tune revisions in this session."""
        return {"status": "success", "history": ve_optimizer.get_history()}

    @app.post("/api/optimizer/revert")
    async def optimizer_revert(payload: dict):
        """Reverts active VE recommendations to a selected historical revision."""
        rev_id = (payload or {}).get("id")
        if not rev_id:
            return {"status": "error", "message": "Missing revision id"}
        res = ve_optimizer.revert_to_revision(rev_id)
        if res is None:
            return {"status": "error", "message": f"Revision {rev_id} not found"}
        return {"status": "success", "matrix": matrix_with_context()}

    @app.get("/api/optimizer/autosave_status")
    async def optimizer_autosave_status():
        """Checks whether a previous VE tuning session autosave exists on disk."""
        import json

        p = Path("./data/ve_session_autosave.json")
        if not p.exists():
            return {"available": False}
        try:
            meta = json.loads(p.read_text(encoding="utf-8"))
            return {
                "available": True,
                "saved_at": meta.get("saved_at"),
                "last_source": meta.get("last_source"),
                "total_samples": meta.get("total_samples_ingested", 0),
            }
        except Exception:
            return {"available": False}

    @app.post("/api/optimizer/restore_autosave")
    async def optimizer_restore_autosave():
        """Restores the last autosaved VE tuning session."""
        ok = ve_optimizer.load_state()
        if not ok:
            return {"status": "error", "message": "No autosaved session found."}
        return {"status": "success", "matrix": matrix_with_context()}

    @app.get("/api/session/export_report")
    async def export_session_report():
        """Generates a standalone HTML tuning & diagnostics summary report for the active session."""
        from fastapi.responses import HTMLResponse

        payload = matrix_with_context(include_learn=True)
        cards = payload.get("scorecards") or []
        latest = payload.get("latest_scorecard")
        lines = [
            "<!DOCTYPE html><html><head><meta charset='utf-8'>",
            "<title>Holley EFI Copilot — Session Report</title>",
            "<style>body{font-family:system-ui,sans-serif;background:#0b0f14;color:#e2e8f0;padding:24px;max-width:1100px;margin:auto}h1,h2{color:#00e5ff}table{border-collapse:collapse;width:100%;font-size:12px}th,td{border:1px solid #334155;padding:4px 6px;text-align:right}.warn{color:#ffbe0b}.crit{color:#ff4d6d}</style>",
            "</head><body>",
            "<h1>Holley EFI Copilot — Session Report</h1>",
            f"<p><strong>Vehicle:</strong> {payload.get('platform')} &nbsp;|&nbsp; <strong>Engine:</strong> {payload.get('engine')}</p>",
            f"<p><strong>Source:</strong> {payload.get('last_source')} &nbsp;|&nbsp; <strong>Steady Samples:</strong> {payload.get('total_samples')} &nbsp;|&nbsp; <strong>Cells Populated:</strong> {payload.get('cells_populated')} / 256</p>",
        ]
        if latest:
            lines.append("<h2>Latest WOT Pull Scorecard</h2>")
            lines.append(f"<p>{latest.get('verdict', '')}</p>")
            alerts = latest.get("safety_alerts") or []
            if alerts:
                lines.append("<ul>")
                for a in alerts:
                    cls = "crit" if a.get("level") == "critical" else "warn"
                    lines.append(f"<li class='{cls}'><strong>{a.get('level','').upper()}:</strong> {a.get('message','')}</li>")
                lines.append("</ul>")
        lines.append(f"<h2>16x16 Recommended VE Table (Recent Pulls: {len(cards)})</h2><table><thead><tr><th>MAP\\RPM</th>")
        for rpm in payload.get("rpm_axis", []):
            lines.append(f"<th>{rpm}</th>")
        lines.append("</tr></thead><tbody>")
        for row in payload.get("rows", []):
            lines.append(f"<tr><th>{row['map_kpa']}</th>")
            for c in row["cells"]:
                delta = f" ({c['correction_pct']:+.1f}%)" if c.get("hits", 0) > 0 else ""
                lines.append(f"<td>{c['recommended_ve']:.1f}{delta}</td>")
            lines.append("</tr>")
        lines.append("</tbody></table></body></html>")
        return HTMLResponse(
            content="\n".join(lines),
            headers={"Content-Disposition": "attachment; filename=holley_session_report.html"},
        )
