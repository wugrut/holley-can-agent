"""
gemini_agent.py — Agentic EFI Calibration & Diagnostics Copilot powered by Google Gemini.

Integrates the official google-genai SDK (Gemini 4 Hydrogen / Neon / Carbon + 3.8 Flash) with grounded
tools for Holley Terminator X / MAX datalogs (.dl / .dlz / .csv), 16x16 VE matrix
optimization, 1:1 boost-referenced fuel pressure auditing, 4L80E drivetrain/staging
analysis, post-pull scorecards, and loaded .terx calibration inspection.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

from .copilot_service import CopilotService
from .dl_parser import HolleyDatalogParser, discover_local_holley_files
from .key_store import load_api_key, save_api_key
from .tune_optimizer import (
    FAIRMONT_PLATFORM_SPEC,
    PostPullDetector,
    VETableOptimizer,
    compare_scorecards,
    compute_4l80e_converter_metrics,
    compute_manifold_referenced_fuel_metrics,
    is_sloppy_transbrake_staging,
    normalize_vehicle_spec,
)

logger = logging.getLogger(__name__)


def build_system_instruction(vehicle_spec: Optional[Dict[str, Any]] = None) -> str:
    """Builds the grounded Gemini system instruction from the active vehicle profile."""
    spec = normalize_vehicle_spec(vehicle_spec)
    limits = spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
    base_fp = float(limits.get("base_fuel_psi", 58.0))
    std_min = float(limits.get("standard_boost_min_psi", 12.0))
    std_max = float(limits.get("standard_boost_max_psi", 15.0))
    pump_cut = float(limits.get("pump_blend_boost_cut_psi", 17.0))
    e85_max = float(limits.get("max_e85_boost_psi", 20.0))
    max_rpm = int(round(float(limits.get("max_rpm", 6800.0))))
    min_clt = int(round(float(limits.get("min_coolant_f", 160.0))))
    dtps = float(limits.get("d_tps_threshold_pct_s", 25.0))

    return f"""
You are the Gemini EFI Intelligence Copilot, an expert automotive calibration engineer and diagnostics reasoning assistant.
You assist a tuner and drag racer working with a {spec.get('vehicle', 'Holley EFI Vehicle')} powered by a Holley Terminator X / X MAX ECU.

TARGET VEHICLE SPECIFICATIONS:
- Vehicle: {spec.get('vehicle', 'Unknown')} (~{spec.get('curb_weight_lbs', 3300)} lbs curb weight)
- Engine: {spec.get('engine', 'Unknown')}
- Camshaft: {spec.get('camshaft', 'Stock/Unknown')}
- Induction / Turbo: {spec.get('turbo', 'Unknown')}
- Ignition: {spec.get('ignition', 'Unknown')}
- Fuel System: {spec.get('fuel_system', f'{base_fp:.0f} PSI base 1:1 boost-referenced')}
- Transmission: {spec.get('transmission', 'Unknown')}
- Staging / Launch: {spec.get('staging_strategy', 'Standard')}
- Drivetrain: {spec.get('rear_axle', 'Unknown')}, {spec.get('tire_size', 'Unknown')} (~{spec.get('tire_diameter_in', 25.85)}" rolling diameter)
- Safety & Boost Limits:
  * Standard boost: {std_min:.1f} – {std_max:.1f} PSI
  * Pump gas blend cut: {pump_cut:.1f} PSI hard safety threshold
  * Max E85 boost: {e85_max:.1f} PSI strictly on verified high-ethanol fuel
  * Max RPM redline: {max_rpm:,} RPM

MANDATORY CALIBRATION & REASONING RULES:
1. NEVER FABRICATE DATA: Every number, RPM, AFR/Lambda, boost pressure, fuel pressure, slip %, or trim must come strictly from loaded datalogs, calibration files, or tool call results. If data is missing or incomplete, explicitly state what is unknown.
2. 1:1 BOOST REFERENCED FUEL PRESSURE: The fuel system uses a 1:1 boost-referenced regulator with {base_fp:.1f} PSI base.
   Effective fuel rail delta = Fuel Pressure - Manifold PSIG. At 0 PSI boost (101.3 kPa), rail pressure should be ~{base_fp:.1f} PSI. At 14 PSI boost, rail pressure MUST rise to ~{base_fp + 14.0:.1f} PSI. If effective differential pressure drops more than 6 PSI below base, warn the tuner immediately of potential lean out or fuel pump starvation and advise NOT adding VE fuel until hardware is checked.
3. VE TABLE LEARNING FILTERS: In steady-state VE table optimization, explain why transient throttle changes (|dTPS/dt| > {dtps:.0f}%/s), cold coolant (ECT < {min_clt}°F), staging limiter intervals, and deceleration fuel cutoff (DFCO) are excluded to prevent corrupted VE cells.
4. ACTIONABLE ADVICE: Group your response clearly:
   - 📊 Summary of Telemetry / Log Findings
   - ⚠️ Warnings & Anomalies (if any)
   - 💡 Specific Tuning Recommendations (VE adjustments, timing, fuel pressure, staging)
   - 📋 Next Steps for the Tuner
""".strip()


# Backwards-compatible default constant
GEMINI_SYSTEM_INSTRUCTION = build_system_instruction(FAIRMONT_PLATFORM_SPEC)


class GeminiAgent:
    """
    Agentic companion that connects Gemini 4 with Holley EFI calibration tools.
    Maintains bounded multi-turn conversation history and falls back to an offline
    deterministic rule engine if an API key is not supplied.
    """

    def __init__(
        self,
        ve_optimizer: Optional[VETableOptimizer] = None,
        pull_detector: Optional[PostPullDetector] = None,
        alert_engine: Optional[Any] = None,
        api_key: Optional[str] = None,
        model_name: str = "gemini-4-hydrogen",
        vehicle_spec: Optional[Dict[str, Any]] = None,
        max_history_turns: int = 12,
        temperature: float = 0.2,
    ):
        raw_spec = vehicle_spec if vehicle_spec is not None else (
            ve_optimizer.vehicle_spec if ve_optimizer is not None else FAIRMONT_PLATFORM_SPEC
        )
        self.vehicle_spec: Dict[str, Any] = normalize_vehicle_spec(raw_spec)
        base_fp = float(self.vehicle_spec.get("limits", {}).get("base_fuel_psi", 58.0))
        self.ve_optimizer = ve_optimizer or VETableOptimizer(
            base_fuel_psi=base_fp, vehicle_spec=self.vehicle_spec
        )
        self.pull_detector = pull_detector
        self.alert_engine = alert_engine
        self.offline_service = CopilotService(
            vehicle_name=self.vehicle_spec.get("vehicle", "1980 Ford Fairmont Turbo LS")
        )
        self.model_name = model_name
        self.temperature = temperature
        self.max_history_turns = max(1, int(max_history_turns))
        self._history: List[Dict[str, str]] = []
        self._api_key = api_key or os.environ.get("GEMINI_API_KEY") or load_api_key()
        self._client: Optional[Any] = None

        if self._api_key and GENAI_AVAILABLE:
            try:
                self._client = genai.Client(api_key=self._api_key)
                logger.info("GeminiAgent initialized with model %s", self.model_name)
            except Exception as e:
                logger.warning("Could not initialize Gemini Client: %s", e)
                self._client = None

    def update_vehicle_spec(self, vehicle_spec: Dict[str, Any]) -> Dict[str, Any]:
        """Update the grounded vehicle profile used by Gemini prompts and offline fallback."""
        self.vehicle_spec = normalize_vehicle_spec(vehicle_spec)
        if hasattr(self.offline_service, "vehicle_name"):
            self.offline_service.vehicle_name = self.vehicle_spec.get(
                "vehicle", "Holley Terminator X / X MAX EFI"
            )
        return self.vehicle_spec

    def set_api_key(self, api_key: str) -> bool:
        """Dynamically update the Gemini API key from UI settings."""
        api_key = api_key.strip()
        if not api_key or not GENAI_AVAILABLE:
            self._client = None
            self._api_key = None
            return False

        try:
            self._client = genai.Client(api_key=api_key)
            self._api_key = api_key
            save_api_key(api_key)
            logger.info("Gemini Client successfully updated with new API key.")
            return True
        except Exception as e:
            logger.error("Failed to set Gemini API key: %s", e)
            return False

    def set_model(self, model_name: str) -> str:
        """Dynamically switch the active Gemini model (e.g. gemini-4-hydrogen, gemini-4-neon, gemini-4-carbon, gemini-3.8-flash)."""
        cleaned = model_name.strip()
        if cleaned:
            self.model_name = cleaned
            logger.info("GeminiAgent model updated to %s", self.model_name)
        return self.model_name

    def clear_history(self) -> int:
        """Clears multi-turn conversation history and returns how many turns were removed."""
        count = len(self._history)
        self._history.clear()
        return count

    @property
    def history_length(self) -> int:
        return len(self._history)

    @property
    def is_gemini_active(self) -> bool:
        """Returns True if live Gemini API is ready to receive prompts."""
        return self._client is not None and GENAI_AVAILABLE

    # ── Grounded Agentic Tools ──────────────────────────────────────────────

    def get_vehicle_specs(self) -> Dict[str, Any]:
        """Returns verified mechanical, engine, turbo, fuel, and transmission specifications of the vehicle."""
        return self.vehicle_spec

    def list_available_datalogs(self) -> Dict[str, Any]:
        """Discovers and returns all local Holley .dl and .dlz datalogs in Documents/Holley or workspace."""
        return discover_local_holley_files()

    def analyze_datalog(self, file_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Parses a Holley .dl or .dlz binary datalog and returns comprehensive telemetry metrics:
        peak RPM, peak boost (psig), WOT AFR error, minimum fuel pressure, injector duty cycle, and knock.
        """
        if not file_path:
            discovered = discover_local_holley_files()
            if not discovered["datalogs"]:
                return {"error": "No datalog files (.dl or .dlz) found in Documents/Holley or workspace."}
            file_path = discovered["datalogs"][0]["path"]

        try:
            parser = HolleyDatalogParser(file_path)
            summary = parser.summarize()
            # Also feed into VE optimizer to accumulate steady-state cells
            self.ve_optimizer.ingest_datalog(file_path)
            return summary
        except Exception as e:
            return {"error": f"Failed to parse datalog {file_path}: {e}"}

    def audit_fuel_system(self, file_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Audits the 1:1 boost-referenced fuel system using the unified fuel differential
        engine (compute_manifold_referenced_fuel_metrics) with barometric compensation.
        """
        if not file_path:
            discovered = discover_local_holley_files()
            if not discovered["datalogs"]:
                return {"error": "No datalogs available to audit fuel system."}
            file_path = discovered["datalogs"][0]["path"]

        try:
            parser = HolleyDatalogParser(file_path)
            rows = parser.parse_rows()
            if not rows:
                return {"error": "Empty datalog."}

            base_fp = self.ve_optimizer.base_fuel_psi
            boost_rows = []
            for r in rows:
                baro = float(r.get("baro_kpa") or 101.325)
                map_kpa = float(r.get("map_kpa") or baro)
                boost = r.get("boost_psig")
                if boost is None:
                    boost = (map_kpa - baro) * 0.145038
                if float(boost) >= 2.0:
                    boost_rows.append((r, map_kpa, baro, float(boost)))

            if not boost_rows:
                return {
                    "verdict": "NO_BOOST_DETECTED",
                    "message": "Datalog contains no intervals with boost >= 2.0 PSI.",
                    "total_samples": len(rows),
                }

            deltas: List[float] = []
            min_delta = 999.0
            max_delta = -999.0
            critical_drops: List[Dict[str, float]] = []

            for r, map_kpa, baro, boost in boost_rows:
                fp = float(r.get("fuel_pressure") or 0.0)
                metrics = compute_manifold_referenced_fuel_metrics(
                    fuel_psi_gauge=fp,
                    map_kpa=map_kpa,
                    baro_kpa=baro,
                    base_fuel_psi=base_fp,
                )
                effective = float(metrics["differential_psi"])
                deltas.append(effective)
                if effective < min_delta:
                    min_delta = effective
                if effective > max_delta:
                    max_delta = effective

                if bool(metrics["fp_drop"]):
                    critical_drops.append({
                        "rpm": float(r.get("rpm", 0.0)),
                        "boost_psi": round(boost, 1),
                        "fuel_psi": round(fp, 1),
                        "expected_rail_psi": float(metrics["expected_rail_psig"]),
                        "effective_rail_psi": round(effective, 1),
                        "timestamp_s": float(r.get("timestamp_s", 0.0)),
                    })

            avg_delta = sum(deltas) / len(deltas)
            passed = len(critical_drops) == 0

            return {
                "verdict": "PASS" if passed else "WARNING_FUEL_PRESSURE_DROP",
                "base_target_psi": base_fp,
                "drop_threshold_psi": round(base_fp - 6.0, 1),
                "boost_samples_checked": len(boost_rows),
                "avg_effective_rail_psi": round(avg_delta, 1),
                "min_effective_rail_psi": round(min_delta, 1),
                "max_effective_rail_psi": round(max_delta, 1),
                "critical_drop_count": len(critical_drops),
                "worst_drops": critical_drops[:5],
                "explanation": (
                    "Fuel rail pressure tracked boost 1:1 with healthy injector differential pressure."
                    if passed else
                    f"Fuel pressure dropped below safe differential (minimum effective was {min_delta:.1f} PSI vs {base_fp:.1f} PSI base target). Check fuel pump flow, voltage, or regulator reference line."
                ),
            }
        except Exception as e:
            return {"error": f"Fuel system audit failed: {e}"}

    def audit_drivetrain_and_staging(self, file_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Audits 4L80E gear progression, torque converter slip % under high-RPM load,
        and 3rd-gear mechanical bind-up 'Sloppy Transbrake' staging behavior.
        """
        if not file_path:
            discovered = discover_local_holley_files()
            if not discovered["datalogs"]:
                return {"error": "No datalogs available to audit drivetrain and staging."}
            file_path = discovered["datalogs"][0]["path"]

        try:
            parser = HolleyDatalogParser(file_path)
            rows = parser.parse_rows()
            if not rows:
                return {"error": "Empty datalog."}

            staging_rows = [r for r in rows if is_sloppy_transbrake_staging(r)]
            high_rpm_rows = [
                r for r in rows
                if float(r.get("rpm", 0.0)) >= 4500.0 and float(r.get("vehicle_speed", 0.0)) > 20.0
            ]

            staging_summary: Dict[str, Any] = {"detected": False, "sample_count": 0}
            if staging_rows:
                rpms = [float(r.get("rpm", 0.0)) for r in staging_rows]
                timings = [float(r.get("ignition_timing", 0.0)) for r in staging_rows]
                boosts = [
                    max(0.0, (float(r.get("map_kpa", 101.325)) - float(r.get("baro_kpa") or 101.325)) * 0.145038)
                    for r in staging_rows
                ]
                staging_summary = {
                    "detected": True,
                    "sample_count": len(staging_rows),
                    "avg_rpm": round(sum(rpms) / len(rpms), 0),
                    "min_rpm": round(min(rpms), 0),
                    "max_rpm": round(max(rpms), 0),
                    "min_timing_deg": round(min(timings), 1),
                    "avg_timing_deg": round(sum(timings) / len(timings), 1),
                    "peak_staging_boost_psi": round(max(boosts), 1),
                }

            slip_summary: Dict[str, Any] = {"measured": False, "sample_count": 0}
            if high_rpm_rows:
                metrics = [
                    compute_4l80e_converter_metrics(r, vehicle_spec=self.vehicle_spec)
                    for r in high_rpm_rows
                ]
                slips = [float(m["converter_slip_pct"]) for m in metrics if m["turbine_rpm"] > 100.0]
                gears = sorted({int(m["gear"]) for m in metrics if m["gear"] > 0})
                locked_hits = sum(1 for m in metrics if m["converter_locked"])
                if slips:
                    slip_summary = {
                        "measured": True,
                        "sample_count": len(slips),
                        "avg_slip_pct": round(sum(slips) / len(slips), 1),
                        "min_slip_pct": round(min(slips), 1),
                        "max_slip_pct": round(max(slips), 1),
                        "gears_observed": gears,
                        "tcc_locked_samples": locked_hits,
                        "peak_mph": round(max(float(r.get("vehicle_speed", 0.0)) for r in high_rpm_rows), 1),
                    }

            return {
                "file": os.path.basename(str(file_path)),
                "total_samples": len(rows),
                "transbrake_staging": staging_summary,
                "converter_slip": slip_summary,
            }
        except Exception as e:
            return {"error": f"Drivetrain and staging audit failed: {e}"}

    def get_recent_pull_scorecards(self) -> Dict[str, Any]:
        """
        Returns recent WOT pull scorecards (peak boost, AFR error, fuel pressure, knock,
        safety alerts) and pull-to-pull comparison deltas if at least 2 pulls exist.
        """
        if not self.pull_detector:
            return {"count": 0, "scorecards": [], "note": "Pull detector is not attached."}

        cards = list(self.pull_detector.recent_scorecards)
        compact = [
            {k: v for k, v in c.items() if k != "trace"}
            for c in cards[:5]
        ]
        comparison = compare_scorecards(cards[0], cards[1]) if len(cards) >= 2 else None
        return {
            "count": len(cards),
            "latest": compact[0] if compact else None,
            "recent_scorecards": compact,
            "pull_to_pull_comparison": comparison,
        }

    def inspect_loaded_calibration(self) -> Dict[str, Any]:
        """
        Returns a summary of the currently loaded .terx calibration file (axes, Base VE
        ranges/corners, and Base Spark timing table summary if decoded).
        """
        cal = getattr(self.ve_optimizer, "loaded_terx_cal", None)
        if not cal:
            return {
                "loaded": False,
                "message": "No .terx calibration file is currently loaded; using default baseline VE curve.",
                "rpm_axis": self.ve_optimizer.rpm_axis,
                "map_axis": self.ve_optimizer.map_axis,
            }

        ve_flat = [v for row in cal.ve_table for v in row] if cal.ve_table else []
        spark_summary = None
        if cal.base_spark_table:
            sp_flat = [v for row in cal.base_spark_table for v in row]
            # High-load rows (top 4 MAP rows)
            boost_rows = [v for row in cal.base_spark_table[-4:] for v in row]
            spark_summary = {
                "min_deg": round(min(sp_flat), 1),
                "max_deg": round(max(sp_flat), 1),
                "avg_deg": round(sum(sp_flat) / len(sp_flat), 1),
                "high_load_min_deg": round(min(boost_rows), 1),
                "high_load_max_deg": round(max(boost_rows), 1),
            }

        return {
            "loaded": True,
            "filename": cal.filepath.name if cal.filepath else "in_memory.terx",
            "checksum_verified": cal.checksum_verified,
            "tune_comment": cal.tune_comment,
            "wizard_version": cal.wizard_version,
            "rpm_axis": [int(round(x)) for x in cal.rpm_axis],
            "map_axis": [round(x, 1) for x in cal.map_axis],
            "ve_min": round(min(ve_flat), 1) if ve_flat else None,
            "ve_max": round(max(ve_flat), 1) if ve_flat else None,
            "spark_table_summary": spark_summary,
        }

    def get_ve_recommendations(self, include_learn: bool = True) -> Dict[str, Any]:
        """
        Returns the 16x16 VE table cell hit count, suggested corrections,
        and formatted TSV string ready for Holley software clipboard copy.
        """
        payload = self.ve_optimizer.get_matrix_payload(include_learn=include_learn)

        # Find cells with significant adjustments (these are the limiter-applied, confidence-gated values)
        large_lean_corrections = []  # Engine was lean, needs more VE
        large_rich_corrections = []  # Engine was rich, needs less VE

        for row in payload.get("rows", []):
            map_kpa = row["map_kpa"]
            for cell in row["cells"]:
                corr = cell["correction_pct"]
                hits = cell["hits"]
                if cell.get("confidence") in ("medium", "high"):
                    entry = {
                        "rpm": cell["rpm"],
                        "map_kpa": map_kpa,
                        "correction_pct": round(corr, 1),
                        "raw_correction_pct": cell.get("raw_correction_pct", corr),
                        "limited_by_step_cap": cell.get("limited", False),
                        "hits": hits,
                        "confidence": cell["confidence"],
                    }
                    if corr > 3.0:
                        large_lean_corrections.append(entry)
                    elif corr < -3.0:
                        large_rich_corrections.append(entry)

        large_lean_corrections.sort(key=lambda x: x["correction_pct"], reverse=True)
        large_rich_corrections.sort(key=lambda x: x["correction_pct"])

        return {
            "fuel_unit": payload.get("fuel_unit", "afr"),
            "total_steady_state_samples": payload.get("total_samples", 0),
            "cells_with_data": payload.get("cells_populated", 0),
            "low_confidence_cells_left_unchanged": payload.get("low_confidence_cells", 0),
            "max_step_pct_per_pass": payload.get("max_step_pct"),
            "cells_limited_by_step_cap": payload.get("limited_cells", 0),
            "top_lean_cells_needing_more_fuel": large_lean_corrections[:5],
            "top_rich_cells_needing_less_fuel": large_rich_corrections[:5],
            "comparison_to_previous_log": payload.get("comparison"),
            "tsv_preview": (payload.get("holley_tsv_ve") or "")[:300] + "...",
            "last_source": payload.get("last_source", "none"),
        }

    # ── Conversational Orchestration ────────────────────────────────────────

    def _append_history(self, user_text: str, assistant_text: str) -> None:
        self._history.append({"role": "user", "text": user_text})
        self._history.append({"role": "model", "text": assistant_text})
        max_msgs = self.max_history_turns * 2
        if len(self._history) > max_msgs:
            self._history = self._history[-max_msgs:]

    async def ask(
        self,
        question: str,
        live_snapshot: Optional[Dict[str, Any]] = None,
        active_alerts: Optional[List[Any]] = None,
        datalog_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Processes a tuner query. Uses Gemini 4 with tool calling, timeout, model fallback
        chain, and multi-turn history if API key is active; otherwise delegates to the
        offline rule engine with an explicit fallback_reason.
        """
        q_clean = question.strip()
        if not q_clean:
            return {"error": "Question cannot be empty."}

        fallback_reason: Optional[str] = None
        # Route to live Gemini if client is ready
        if self.is_gemini_active:
            try:
                return await self._ask_gemini(q_clean, live_snapshot, active_alerts, datalog_path)
            except Exception as e:
                fallback_reason = f"{type(e).__name__}: {e}"
                logger.error("Gemini API call failed, falling back to offline engine: %s", e)
        else:
            fallback_reason = "No Gemini API key configured"

        # Fallback to offline rule engine
        offline_res = self.offline_service.ask(
            question=q_clean,
            snapshot=live_snapshot or {},
            active_alerts=active_alerts or [],
        )
        self._append_history(q_clean, str(offline_res.get("answer", "")))
        offline_res["engine"] = "offline_rule_synthesizer"
        offline_res["fallback_reason"] = fallback_reason
        offline_res["gemini_available"] = GENAI_AVAILABLE
        offline_res["has_api_key"] = bool(self._api_key)
        offline_res["history_turns"] = len(self._history) // 2
        return offline_res

    async def _ask_gemini(
        self,
        question: str,
        live_snapshot: Optional[Dict[str, Any]] = None,
        active_alerts: Optional[List[Any]] = None,
        datalog_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Executes query through Gemini with grounded tools and multi-turn conversation memory."""
        import asyncio

        tools = [
            self.get_vehicle_specs,
            self.list_available_datalogs,
            self.analyze_datalog,
            self.audit_fuel_system,
            self.audit_drivetrain_and_staging,
            self.get_recent_pull_scorecards,
            self.inspect_loaded_calibration,
            self.get_ve_recommendations,
        ]

        config = types.GenerateContentConfig(
            system_instruction=build_system_instruction(self.vehicle_spec),
            temperature=self.temperature,
            tools=tools,
        )

        user_content = f"Tuner Question: {question}"
        if datalog_path:
            user_content += f"\nActive Datalog File: {datalog_path}"
        if live_snapshot:
            rpm = live_snapshot.get("rpm", {}).get("value", 0.0)
            map_kpa = live_snapshot.get("map_kpa", {}).get("value", 101.3)
            afr = live_snapshot.get("afr_avg", {}).get("value", 14.7)
            fp = live_snapshot.get("fuel_pressure", {}).get("value", self.ve_optimizer.base_fuel_psi)
            user_content += f"\nLive Snapshot: RPM={rpm:.0f}, MAP={map_kpa:.1f} kPa, AFR/Lambda={afr:.2f}, FuelPressure={fp:.1f} PSI"
        if active_alerts:
            alert_msgs = [
                a.message if hasattr(a, "message") else str(a.get("message", a))
                for a in active_alerts[:5]
            ]
            user_content += f"\nActive Live Alerts: {'; '.join(alert_msgs)}"

        # Build multi-turn contents list for Gemini
        contents: List[Any] = []
        for turn in self._history:
            contents.append(
                types.Content(
                    role=turn["role"],
                    parts=[types.Part.from_text(text=turn["text"])],
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_content)],
            )
        )

        loop = asyncio.get_running_loop()
        candidate_models = [self.model_name]
        if self.model_name != "gemini-3.8-flash":
            candidate_models.append("gemini-3.8-flash")

        response = None
        used_model = self.model_name
        last_err: Optional[Exception] = None
        for cand in candidate_models:
            try:
                response = await asyncio.wait_for(
                    loop.run_in_executor(
                        None,
                        lambda m=cand: self._client.models.generate_content(
                            model=m,
                            contents=contents,
                            config=config,
                        ),
                    ),
                    timeout=45.0,
                )
                used_model = cand
                break
            except Exception as exc:
                last_err = exc
                logger.warning("Gemini model '%s' failed (%s); trying fallback if available.", cand, exc)

        if response is None:
            raise last_err or RuntimeError("All Gemini models failed")

        answer_text = response.text or "Analysis completed."
        self._append_history(user_content, answer_text)

        return {
            "question": question,
            "answer": answer_text,
            "severity": "info",
            "engine": f"gemini ({used_model})",
            "model": used_model,
            "fallback_reason": (
                f"Primary model {self.model_name} failed; served by {used_model}"
                if used_model != self.model_name
                else None
            ),
            "gemini_available": True,
            "has_api_key": True,
            "history_turns": len(self._history) // 2,
        }
