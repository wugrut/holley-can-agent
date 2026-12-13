"""
ve_optimizer.py — 16x16 Fuel VE Table Optimizer with transient rejection, wideband O2
transport delay alignment, Lambda/AFR dual-unit support, and .terx calibration integration.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Union

from ..dl_parser import HolleyDatalogParser
from ..terx_parser import TerxCalibration
from .vehicle_physics import (
    FAIRMONT_PLATFORM_SPEC,
    MAP_AXIS,
    RPM_AXIS,
    _nearest_index,
    compute_manifold_referenced_fuel_metrics,
    estimate_wideband_transport_delay_s,
    is_sloppy_transbrake_staging,
    normalize_vehicle_spec,
)

logger = logging.getLogger(__name__)


@dataclass
class _HistoryState:
    """Historical engine operating state for Wideband O2 transport delay alignment."""
    timestamp_s: float
    rpm: float
    map_kpa: float
    tps: float
    base_ve: float
    fuel_psi: float
    diff_fuel_psi: float
    knock: float
    fp_drop: bool
    is_steady: bool


def _bilinear_axis_weights(axis: List[int], val: float) -> List[tuple[int, float]]:
    """
    Compute 1D linear interpolation weights along an ascending axis matching
    Holley Terminator X ECU table interpolation.
    Returns 1 entry (idx, 1.0) on exact/clamped breakpoints, or 2 entries summing to 1.0.
    """
    if not axis:
        return []
    if val <= axis[0]:
        return [(0, 1.0)]
    if val >= axis[-1]:
        return [(len(axis) - 1, 1.0)]
    for i in range(len(axis) - 1):
        lo, hi = axis[i], axis[i + 1]
        if lo <= val <= hi:
            if hi == lo:
                return [(i, 1.0)]
            frac = (val - lo) / (hi - lo)
            if frac <= 1e-6:
                return [(i, 1.0)]
            if frac >= 1.0 - 1e-6:
                return [(i + 1, 1.0)]
            return [(i, 1.0 - frac), (i + 1, frac)]
    return [(_nearest_index(axis, val), 1.0)]


@dataclass
class VECellAccumulator:
    """Accumulates steady-state, transport-delay-aligned telemetry hits for a (MAP, RPM) cell."""
    hits: int = 0
    weight_sum: float = 0.0
    sum_afr: float = 0.0
    sum_target_afr: float = 0.0
    sum_cl_comp: float = 0.0
    sum_learn: float = 0.0
    sum_base_ve: float = 0.0
    sum_fuel_psi: float = 0.0
    sum_diff_fuel_psi: float = 0.0
    sum_knock: float = 0.0
    fuel_psi_drop_hits: float = 0.0

    def add_sample(
        self,
        afr: float,
        target_afr: float,
        cl_comp: float,
        learn: float,
        base_ve: float,
        fuel_psi: float,
        diff_fuel_psi: float,
        knock: float,
        fp_drop: bool,
        weight: float = 1.0,
    ) -> None:
        w = max(0.0, float(weight))
        if w <= 0.0:
            return
        if w >= 0.25:
            self.hits += 1
        self.weight_sum += w
        self.sum_afr += afr * w
        self.sum_target_afr += target_afr * w
        self.sum_cl_comp += cl_comp * w
        self.sum_learn += learn * w
        self.sum_base_ve += base_ve * w
        self.sum_fuel_psi += fuel_psi * w
        self.sum_diff_fuel_psi += diff_fuel_psi * w
        self.sum_knock += knock * w
        if fp_drop:
            self.fuel_psi_drop_hits += w


class VETableOptimizer:
    """
    16x16 Fuel VE Optimizer (RPM 500..7000 vs MAP 20..260 kPa by default, or exact .terx axes).

    Implements:
      - Coolant Temp > min_coolant_f verification
      - DFCO (Decel Fuel Cutoff) exclusion (both Gasoline AFR and Lambda scales)
      - Transient TPS/MAP rate-of-change rejection (|dTPS/dt| > 25%/s, |dMAP/dt| > 65 kPa/s)
      - 3rd-gear "Sloppy Transbrake" staging exclusion
      - Wideband O2 transport delay time-shift (100–150 ms velocity-dependent lookback)
      - Multiplicative VE correction with per-pass step capping and fuel-pressure-drop interlock
    """

    def __init__(
        self,
        base_fuel_psi: Optional[float] = None,
        min_coolant_f: Optional[float] = None,
        d_tps_threshold: float = 25.0,
        d_map_threshold: float = 65.0,
        steady_trim_target_pct: float = 2.0,
        max_step_pct: float = 5.0,
        min_hits: int = 5,
        vehicle_spec: Optional[Dict[str, Any]] = None,
    ):
        self.vehicle_spec: Dict[str, Any] = normalize_vehicle_spec(vehicle_spec)
        spec_limits = self.vehicle_spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
        self.base_fuel_psi = (
            float(base_fuel_psi)
            if base_fuel_psi is not None
            else float(spec_limits.get("base_fuel_psi", 58.0))
        )
        self.min_coolant_f = (
            float(min_coolant_f)
            if min_coolant_f is not None
            else float(spec_limits.get("min_coolant_f", 160.0))
        )
        self.d_tps_threshold = d_tps_threshold
        self.d_map_threshold = d_map_threshold
        self.steady_trim_target_pct = steady_trim_target_pct
        self.max_step_pct = max_step_pct
        self.min_hits = min_hits
        self._loaded_name: Optional[str] = None
        self._prev_snapshot: Optional[Dict[str, Any]] = None
        self.tune_history: List[Dict[str, Any]] = []
        self.loaded_terx_path: Optional[str] = None
        self.loaded_terx_comment: Optional[str] = None
        self.loaded_terx_cal: Optional[TerxCalibration] = None
        self.custom_spark_table: Optional[List[List[float]]] = None
        self.manual_ve_overrides: Dict[tuple[int, int], float] = {}
        self.last_datalog_embedded_tune: Optional[str] = None
        self.last_export_spark_patched: bool = False
        self.last_export_knock_pulled: int = 0
        self.lambda_samples: int = 0

        self.rpm_axis = list(RPM_AXIS)
        self.map_axis = list(MAP_AXIS)
        self.grid: List[List[VECellAccumulator]] = [
            [VECellAccumulator() for _ in range(16)] for _ in range(16)
        ]
        self.total_samples_ingested = 0
        self.filtered_samples = 0
        self.transient_rejected_samples = 0
        self.dfco_rejected_samples = 0
        self.cold_rejected_samples = 0
        self.staging_rejected_samples = 0
        self.enrichment_rejected_samples = 0
        self.last_source: str = "live"

        self._prev_ts: Optional[float] = None
        self._prev_tps: Optional[float] = None
        self._prev_map: Optional[float] = None
        self._history_buffer: Deque[_HistoryState] = deque(maxlen=64)
        self._matrix_cache: Dict[tuple, Dict[str, Any]] = {}
        self._lock = threading.RLock()

        self.default_base_ve: List[List[float]] = self._build_default_base_ve()

    def _invalidate_cache(self) -> None:
        self._matrix_cache.clear()

    def _build_default_base_ve(self) -> List[List[float]]:
        """Seeds a realistic baseline 16x16 Turbo LS Base VE curve."""
        table: List[List[float]] = []
        for map_val in self.map_axis:
            row: List[float] = []
            load_factor = (map_val - 20.0) / 240.0
            for rpm_val in self.rpm_axis:
                rpm_curve = 1.0 - abs(rpm_val - 5000.0) / 9200.0
                ve = (36.0 + load_factor * 54.0) * rpm_curve + (load_factor * 15.0)
                row.append(round(max(25.0, min(128.0, ve)), 1))
            table.append(row)
        return table

    def update_vehicle_spec(self, vehicle_spec: Dict[str, Any]) -> None:
        """Update active vehicle profile thresholds live without restarting the server."""
        with self._lock:
            self.vehicle_spec = normalize_vehicle_spec(vehicle_spec)
            spec_limits = self.vehicle_spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
            self.base_fuel_psi = float(spec_limits.get("base_fuel_psi", self.base_fuel_psi))
            self.min_coolant_f = float(spec_limits.get("min_coolant_f", self.min_coolant_f))
            self._invalidate_cache()

    def reset(self) -> None:
        with self._lock:
            self.grid = [[VECellAccumulator() for _ in range(16)] for _ in range(16)]
            self.total_samples_ingested = 0
            self.filtered_samples = 0
            self.transient_rejected_samples = 0
            self.dfco_rejected_samples = 0
            self.cold_rejected_samples = 0
            self.staging_rejected_samples = 0
            self.enrichment_rejected_samples = 0
            self.lambda_samples = 0
            self.manual_ve_overrides.clear()
            self.last_datalog_embedded_tune = None
            self._prev_ts = None
            self._prev_tps = None
            self._prev_map = None
            self._history_buffer.clear()
            self._invalidate_cache()

    def save_revision(self, note: str = "") -> Dict[str, Any]:
        """Saves a restorable snapshot of the current VE matrix to tune_history."""
        if self.total_samples_ingested == 0:
            return {}
        rev_id = f"rev_{len(self.tune_history) + 1}_{int(time.time())}"
        payload = self.get_matrix_payload(include_learn=True, include_comparison=False)
        grid_data = [
            [
                {
                    "hits": cell.hits,
                    "weight_sum": cell.weight_sum,
                    "sum_afr": cell.sum_afr,
                    "sum_target_afr": cell.sum_target_afr,
                    "sum_cl_comp": cell.sum_cl_comp,
                    "sum_learn": cell.sum_learn,
                    "sum_base_ve": cell.sum_base_ve,
                    "sum_fuel_psi": cell.sum_fuel_psi,
                    "sum_diff_fuel_psi": cell.sum_diff_fuel_psi,
                    "sum_knock": cell.sum_knock,
                    "fuel_psi_drop_hits": cell.fuel_psi_drop_hits,
                }
                for cell in row
            ]
            for row in self.grid
        ]
        rev = {
            "id": rev_id,
            "timestamp": time.time(),
            "source": self.last_source,
            "note": note,
            "cells_populated": payload.get("cells_populated", 0),
            "total_samples": self.total_samples_ingested,
            "grid_data": grid_data,
            "manual_ve_overrides": {f"{m}:{r}": v for (m, r), v in self.manual_ve_overrides.items()},
        }
        self.tune_history.append(rev)
        if len(self.tune_history) > 20:
            self.tune_history.pop(0)
        self._invalidate_cache()
        return rev

    def revert_to_revision(self, rev_id: str) -> Optional[Dict[str, Any]]:
        """Restores the VE table and accumulators from a historical revision."""
        with self._lock:
            target_rev = next((r for r in self.tune_history if r["id"] == rev_id), None)
            if not target_rev:
                return None
            self.reset()
            grid_data = target_rev.get("grid_data", [])
            for m_idx in range(min(16, len(grid_data))):
                for r_idx in range(min(16, len(grid_data[m_idx]))):
                    d = grid_data[m_idx][r_idx]
                    acc = self.grid[m_idx][r_idx]
                    acc.hits = d["hits"]
                    acc.weight_sum = float(d.get("weight_sum", d["hits"]))
                    acc.sum_afr = d["sum_afr"]
                    acc.sum_target_afr = d["sum_target_afr"]
                    acc.sum_cl_comp = d["sum_cl_comp"]
                    acc.sum_learn = d["sum_learn"]
                    acc.sum_base_ve = d["sum_base_ve"]
                    acc.sum_fuel_psi = d["sum_fuel_psi"]
                    acc.sum_diff_fuel_psi = d["sum_diff_fuel_psi"]
                    acc.sum_knock = d["sum_knock"]
                    acc.fuel_psi_drop_hits = d["fuel_psi_drop_hits"]
            self.total_samples_ingested = target_rev.get("total_samples", 0)
            saved_ov = target_rev.get("manual_ve_overrides") or {}
            self.manual_ve_overrides = {}
            for k, v in saved_ov.items():
                try:
                    m_s, r_s = k.split(":")
                    self.manual_ve_overrides[(int(m_s), int(r_s))] = float(v)
                except Exception:
                    pass
            self.last_source = f"{target_rev.get('source', 'unknown')} (Reverted to {rev_id})"
            return self.get_matrix_payload()

    def save_state(self, state_path: Union[str, Path] = "./data/ve_session_autosave.json") -> bool:
        """Persist current VE grid and revision history to disk atomically."""
        with self._lock:
            if self.total_samples_ingested == 0 and not self.tune_history:
                return False
            p = Path(state_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            snapshot = {
                "saved_at": time.time(),
                "last_source": self.last_source,
                "total_samples_ingested": self.total_samples_ingested,
                "rpm_axis": self.rpm_axis,
                "map_axis": self.map_axis,
                "grid": [
                    [
                        {
                            "hits": c.hits,
                            "weight_sum": c.weight_sum,
                            "sum_afr": c.sum_afr,
                            "sum_target_afr": c.sum_target_afr,
                            "sum_cl_comp": c.sum_cl_comp,
                            "sum_learn": c.sum_learn,
                            "sum_base_ve": c.sum_base_ve,
                            "sum_fuel_psi": c.sum_fuel_psi,
                            "sum_diff_fuel_psi": c.sum_diff_fuel_psi,
                            "sum_knock": c.sum_knock,
                            "fuel_psi_drop_hits": c.fuel_psi_drop_hits,
                        }
                        for c in row
                    ]
                    for row in self.grid
                ],
                "tune_history": self.tune_history[-10:],
            }
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(snapshot), encoding="utf-8")
            tmp.replace(p)
            return True

    def load_state(self, state_path: Union[str, Path] = "./data/ve_session_autosave.json") -> bool:
        """Restore a previously autosaved VE grid and revision history."""
        p = Path(state_path)
        if not p.exists():
            return False
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("Failed to read VE autosave %s: %s", p, e)
            return False

        with self._lock:
            self.reset()
            if isinstance(data.get("rpm_axis"), list) and len(data["rpm_axis"]) == 16:
                self.rpm_axis = [int(x) for x in data["rpm_axis"]]
            if isinstance(data.get("map_axis"), list) and len(data["map_axis"]) == 16:
                self.map_axis = [int(x) for x in data["map_axis"]]
            grid_data = data.get("grid") or []
            for m_idx in range(min(16, len(grid_data))):
                for r_idx in range(min(16, len(grid_data[m_idx]))):
                    d = grid_data[m_idx][r_idx]
                    acc = self.grid[m_idx][r_idx]
                    acc.hits = int(d.get("hits", 0))
                    acc.weight_sum = float(d.get("weight_sum", acc.hits))
                    acc.sum_afr = float(d.get("sum_afr", 0.0))
                    acc.sum_target_afr = float(d.get("sum_target_afr", 0.0))
                    acc.sum_cl_comp = float(d.get("sum_cl_comp", 0.0))
                    acc.sum_learn = float(d.get("sum_learn", 0.0))
                    acc.sum_base_ve = float(d.get("sum_base_ve", 0.0))
                    acc.sum_fuel_psi = float(d.get("sum_fuel_psi", 0.0))
                    acc.sum_diff_fuel_psi = float(d.get("sum_diff_fuel_psi", 0.0))
                    acc.sum_knock = float(d.get("sum_knock", 0.0))
                    acc.fuel_psi_drop_hits = float(d.get("fuel_psi_drop_hits", 0.0))
            self.total_samples_ingested = int(data.get("total_samples_ingested", 0))
            self.last_source = str(data.get("last_source", "Restored Session"))
            if isinstance(data.get("tune_history"), list):
                self.tune_history = data["tune_history"]
            self._invalidate_cache()
            return True

    def load_terx_tune(self, filepath_or_bytes: Union[str, Path, bytes, bytearray]) -> TerxCalibration:
        """
        Load a Holley .terx calibration directly into the optimizer.
        Updates self.rpm_axis, self.map_axis, and self.default_base_ve to match the vehicle's exact tune.
        """
        if isinstance(filepath_or_bytes, (bytes, bytearray)):
            cal = TerxCalibration.from_bytes(filepath_or_bytes)
        else:
            cal = TerxCalibration.from_file(filepath_or_bytes)

        if len(cal.rpm_axis) == 16 and len(cal.map_axis) == 16 and len(cal.ve_table) == 16:
            self.rpm_axis = [int(round(x)) for x in cal.rpm_axis]
            self.map_axis = [int(round(x)) for x in cal.map_axis]
            self.default_base_ve = [[round(cell, 2) for cell in row] for row in cal.ve_table]
            self.loaded_terx_path = str(cal.filepath) if cal.filepath else None
            self.loaded_terx_comment = cal.tune_comment or (cal.filepath.name if cal.filepath else "Loaded .terx")
            self.loaded_terx_cal = cal
            self.custom_spark_table = None
            self.manual_ve_overrides.clear()
            self.grid = [[VECellAccumulator() for _ in range(16)] for _ in range(16)]
            self.total_samples_ingested = 0
            self.last_source = f"TERX: {cal.filepath.name if cal.filepath else 'custom'}"
            self._invalidate_cache()
            self.save_revision()

        return cal

    def load_startup_baseline(
        self,
        map_axis: List[float],
        rpm_axis: List[float],
        ve_table: List[List[float]],
        spark_table: Optional[List[List[float]]] = None,
        label: str = "Startup Base Tune",
        base_fuel_psi: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Load a generated startup baseline (MAP/RPM axes, 16x16 Base VE, and optional Base Spark)
        directly into the live optimizer so the tuner can immediately trace and dial in the build.
        """
        if len(map_axis) != 16 or len(rpm_axis) != 16:
            raise ValueError("MAP and RPM axes must each have 16 breakpoints")
        if len(ve_table) != 16 or any(len(row) != 16 for row in ve_table):
            raise ValueError("ve_table must be a 16x16 matrix")
        with self._lock:
            self.map_axis = [int(round(x)) for x in map_axis]
            self.rpm_axis = [int(round(x)) for x in rpm_axis]
            self.default_base_ve = [[round(float(c), 1) for c in row] for row in ve_table]
            self.custom_spark_table = (
                [[round(float(c), 1) for c in row] for row in spark_table]
                if spark_table and len(spark_table) == 16
                else None
            )
            self.loaded_terx_path = None
            self.loaded_terx_cal = None
            self.loaded_terx_comment = label
            self.manual_ve_overrides.clear()
            if base_fuel_psi is not None and base_fuel_psi > 10.0:
                self.base_fuel_psi = float(base_fuel_psi)
            self.grid = [[VECellAccumulator() for _ in range(16)] for _ in range(16)]
            self.total_samples_ingested = 0
            self.last_source = f"STARTUP: {label}"
            self._invalidate_cache()
            return self.get_matrix_payload(include_learn=True)

    def nudge_ve_cells(
        self,
        cells_desc: List[tuple[int, int]],
        pct_delta: float,
        include_learn: bool = True,
        boost_safety_extrapolate: bool = False,
    ) -> Dict[str, Any]:
        """Nudge selected (row_desc_idx, col_idx) cells by pct_delta (e.g., +1.0% or -2.0%)."""
        pct_clamped = max(-10.0, min(10.0, float(pct_delta)))
        with self._lock:
            payload = self.get_matrix_payload(
                include_learn=include_learn,
                include_comparison=False,
                boost_safety_extrapolate=boost_safety_extrapolate,
            )
            rows = payload["rows"]
            touched = 0
            for row_desc, col_idx in cells_desc:
                if not (0 <= row_desc < 16 and 0 <= col_idx < 16):
                    continue
                cur_ve = float(rows[row_desc]["cells"][col_idx]["recommended_ve"])
                new_ve = round(max(15.0, min(160.0, cur_ve * (1.0 + pct_clamped / 100.0))), 1)
                m_idx = 15 - row_desc
                self.manual_ve_overrides[(m_idx, col_idx)] = new_ve
                touched += 1
            if touched > 0:
                self._invalidate_cache()
                self.save_revision(note=f"Manual nudge {pct_clamped:+.1f}% ({touched} cells)")
            return self.get_matrix_payload(
                include_learn=include_learn,
                boost_safety_extrapolate=boost_safety_extrapolate,
            )

    def smooth_ve_cells(
        self,
        cells_desc: Optional[List[tuple[int, int]]] = None,
        strength: float = 0.5,
        include_learn: bool = True,
        boost_safety_extrapolate: bool = False,
    ) -> Dict[str, Any]:
        """
        Apply Terminator X-style 2D neighbor-weighted smoothing across selected (row_desc_idx, col_idx)
        cells (or the entire 16x16 table if cells_desc is omitted/empty).
        """
        alpha = max(0.1, min(0.9, float(strength)))
        with self._lock:
            payload = self.get_matrix_payload(
                include_learn=include_learn,
                include_comparison=False,
                boost_safety_extrapolate=boost_safety_extrapolate,
            )
            grid_ve = [[float(c["recommended_ve"]) for c in row["cells"]] for row in payload["rows"]]
            targets = (
                [(r, c) for r, c in cells_desc if 0 <= r < 16 and 0 <= c < 16]
                if cells_desc
                else [(r, c) for r in range(16) for c in range(16)]
            )
            if not targets:
                return payload

            for row_desc, col_idx in targets:
                center = grid_ve[row_desc][col_idx]
                w_sum = 0.0
                v_sum = 0.0
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = row_desc + dr, col_idx + dc
                        if 0 <= nr < 16 and 0 <= nc < 16:
                            w = 2.0 if (dr == 0 or dc == 0) else 1.0
                            v_sum += grid_ve[nr][nc] * w
                            w_sum += w
                if w_sum > 0.0:
                    neighbor_avg = v_sum / w_sum
                    smoothed = round(max(15.0, min(160.0, center * (1.0 - alpha) + neighbor_avg * alpha)), 1)
                    m_idx = 15 - row_desc
                    self.manual_ve_overrides[(m_idx, col_idx)] = smoothed

            self._invalidate_cache()
            self.save_revision(note=f"Smooth ({len(targets)} cells)")
            return self.get_matrix_payload(
                include_learn=include_learn,
                boost_safety_extrapolate=boost_safety_extrapolate,
            )

    def export_to_terx(
        self,
        target_path: Union[str, Path],
        source_path: Optional[Union[str, Path]] = None,
        include_learn: bool = True,
        boost_safety_extrapolate: bool = False,
        apply_knock_spark_pull: bool = False,
    ) -> TerxCalibration:
        """
        Export the recommended VE table (and optionally knock-driven spark pulls) directly
        into a .terx calibration file. If source_path is omitted, uses the loaded .terx path.
        """
        src = source_path or self.loaded_terx_path
        if not src:
            raise ValueError("No source .terx calibration specified or previously loaded")

        cal = TerxCalibration.from_file(src)
        payload = self.get_matrix_payload(
            include_learn=include_learn,
            include_comparison=False,
            boost_safety_extrapolate=boost_safety_extrapolate,
        )

        new_ve_grid = [[self.default_base_ve[m][r] for r in range(16)] for m in range(16)]
        new_spark_grid = (
            [[float(v) for v in row] for row in cal.base_spark_table]
            if cal.base_spark_table is not None
            else None
        )
        knock_pulled = 0

        for row in payload["rows"]:
            for cell in row["cells"]:
                m_val = cell["map_kpa"]
                r_val = cell["rpm"]
                m_idx = _nearest_index(self.map_axis, m_val)
                r_idx = _nearest_index(self.rpm_axis, r_val)
                new_ve_grid[m_idx][r_idx] = float(cell["recommended_ve"])
                if (
                    apply_knock_spark_pull
                    and new_spark_grid is not None
                    and float(cell.get("suggested_spark_pull_deg") or 0.0) > 0.0
                ):
                    pull = float(cell["suggested_spark_pull_deg"])
                    new_spark_grid[m_idx][r_idx] = round(max(4.0, new_spark_grid[m_idx][r_idx] - pull), 1)
                    knock_pulled += 1

        cal.update_ve_table(new_ve_grid)
        spark_patched = False
        if apply_knock_spark_pull and new_spark_grid is not None and knock_pulled > 0:
            spark_patched = cal.update_spark_table(new_spark_grid)

        self.last_export_spark_patched = spark_patched
        self.last_export_knock_pulled = knock_pulled
        cal.save(target_path)
        return cal

    def get_history(self) -> List[Dict[str, Any]]:
        """Returns summary list of past tune revisions (newest first)."""
        return [
            {
                "id": r["id"],
                "timestamp": r["timestamp"],
                "source": r["source"],
                "note": r["note"],
                "cells_populated": r["cells_populated"],
                "total_samples": r["total_samples"],
            }
            for r in reversed(self.tune_history)
        ]

    def ingest_row(self, row: Dict[str, float], allow_cold: bool = False) -> bool:
        """
        Ingests a single telemetry row (from live CAN snapshot or .dl datalog),
        performing transient dTPS/dt & dMAP/dt rejection and Wideband O2 transport
        delay alignment (100-150 ms lookback).
        """
        with self._lock:
            return self._ingest_row_locked(row, allow_cold=allow_cold)

    def _ingest_row_locked(self, row: Dict[str, float], allow_cold: bool = False) -> bool:
        now_ts = float(row.get("timestamp_s") or row.get("timestamp") or time.time())
        rpm = row.get("rpm", 0.0)
        map_kpa = row.get("map_kpa", 0.0)
        tps = row.get("tps", 0.0)
        afr = row.get("afr_avg") or row.get("afr_left") or 0.0
        target_afr = row.get("target_afr", 0.0)
        clt = row.get("coolant_temp", 185.0)
        cl_comp = row.get("closed_loop_comp", 0.0)
        learn = row.get("current_learn", 0.0)
        fuel_psi = row.get("fuel_pressure", self.base_fuel_psi)
        baro = row.get("baro_kpa", 101.325) or 101.325
        knock = row.get("knock_retard", 0.0)
        fuel_pw = row.get("fuel_pw", 2.5)

        d_tps_dt = row.get("tps_roc")
        d_map_dt = row.get("map_roc")
        if (d_tps_dt is None or d_map_dt is None) and self._prev_ts is not None:
            dt = now_ts - self._prev_ts
            if 0.002 <= dt <= 1.0:
                if d_tps_dt is None and self._prev_tps is not None:
                    d_tps_dt = (tps - self._prev_tps) / dt
                if d_map_dt is None and self._prev_map is not None:
                    d_map_dt = (map_kpa - self._prev_map) / dt
            elif dt < 0:
                self._history_buffer.clear()

        self._prev_ts = now_ts
        self._prev_tps = tps
        self._prev_map = map_kpa

        d_tps_abs = abs(d_tps_dt) if d_tps_dt is not None else 0.0
        d_map_abs = abs(d_map_dt) if d_map_dt is not None else 0.0
        is_transient = (d_tps_abs > self.d_tps_threshold) or (d_map_abs > self.d_map_threshold)

        if rpm < 400.0 or map_kpa < 15.0:
            self.filtered_samples += 1
            return False

        if not allow_cold and (0.1 < clt < self.min_coolant_f):
            self.filtered_samples += 1
            self.cold_rejected_samples += 1
            return False

        afterstart = row.get("afterstart_enrich", 0.0)
        clt_enrich = row.get("coolant_enrich", 0.0)
        air_temp_enrich = row.get("air_temp_enrich", 0.0)
        iat = row.get("iat", 100.0)
        clt_afr_off = abs(row.get("coolant_afr_offset", 0.0))
        afterstart_active = (0.5 < abs(afterstart) < 99.0) or (abs(afterstart - 100.0) > 1.0 and afterstart > 90.0)
        clt_enrich_active = not allow_cold and (
            (0.5 < abs(clt_enrich) < 99.0) or (abs(clt_enrich - 100.0) > 1.0 and clt_enrich > 90.0) or (clt_afr_off > 0.15)
        )
        mat_enrich_active = (
            (0.5 < abs(air_temp_enrich) < 99.0)
            or (abs(air_temp_enrich - 100.0) > 1.0 and air_temp_enrich > 90.0)
            or (iat > 165.0)
        )
        if afterstart_active or clt_enrich_active or mat_enrich_active:
            self.filtered_samples += 1
            self.enrichment_rejected_samples += 1
            return False

        if is_sloppy_transbrake_staging(row):
            self.filtered_samples += 1
            self.staging_rejected_samples += 1
            return False

        # Exclude DFCO (supports both Gasoline-Scale AFR and Lambda)
        is_lambda = (0.55 <= afr <= 1.45) and (0.55 <= target_afr <= 1.45)
        lean_dfco = (afr > 1.15) if is_lambda else (afr > 16.0)
        if rpm > 1500.0 and tps < 1.5 and (lean_dfco or fuel_pw < 1.1):
            self.filtered_samples += 1
            self.dfco_rejected_samples += 1
            return False

        m_idx_now = _nearest_index(self.map_axis, map_kpa)
        r_idx_now = _nearest_index(self.rpm_axis, rpm)
        base_ve_now = (
            row.get("base_fuel_ve")
            or row.get("estimated_ve")
            or self.default_base_ve[m_idx_now][r_idx_now]
        )

        baro = row.get("baro_kpa", 101.325) or 101.325
        manifold_psig_now = (map_kpa - baro) * 0.145038
        default_rail_psig = self.base_fuel_psi + manifold_psig_now
        raw_fp = row.get("fuel_pressure")
        fuel_psi = float(raw_fp) if (raw_fp is not None and raw_fp > 0.0) else default_rail_psig

        fp_metrics_now = compute_manifold_referenced_fuel_metrics(
            fuel_psi_gauge=fuel_psi,
            map_kpa=map_kpa,
            baro_kpa=baro,
            base_fuel_psi=self.base_fuel_psi,
        )
        diff_fp_now = float(fp_metrics_now["differential_psi"])
        # Interlock VE learning when rail differential drops > 3.0 PSI below base
        fp_drop_now = bool(fp_metrics_now["fp_drop"]) or float(fp_metrics_now["dp_error_psi"]) < -3.0

        current_state = _HistoryState(
            timestamp_s=now_ts,
            rpm=rpm,
            map_kpa=map_kpa,
            tps=tps,
            base_ve=base_ve_now,
            fuel_psi=fuel_psi,
            diff_fuel_psi=diff_fp_now,
            knock=knock,
            fp_drop=fp_drop_now,
            is_steady=not is_transient,
        )
        self._history_buffer.append(current_state)

        if is_transient:
            self.filtered_samples += 1
            self.transient_rejected_samples += 1
            return False

        # Validate wideband O2 & Target AFR/Lambda range (Gasoline AFR 8-20 or Lambda 0.55-1.45)
        valid_afr = (8.0 <= target_afr <= 20.0) and (8.0 <= afr <= 20.0)
        valid_lambda = (0.55 <= target_afr <= 1.45) and (0.55 <= afr <= 1.45)
        if not (valid_afr or valid_lambda):
            self.filtered_samples += 1
            return False
        if valid_lambda:
            self.lambda_samples += 1

        lag_s = estimate_wideband_transport_delay_s(rpm, map_kpa)
        target_ts = now_ts - lag_s
        aligned_state = current_state
        best_dt = abs(current_state.timestamp_s - target_ts)
        for past in reversed(self._history_buffer):
            dt_err = abs(past.timestamp_s - target_ts)
            if dt_err <= best_dt and (now_ts - past.timestamp_s) <= 0.500:
                aligned_state = past
                best_dt = dt_err

        if not aligned_state.is_steady:
            self.filtered_samples += 1
            self.transient_rejected_samples += 1
            return False

        # 4-cell bilinear attribution matching Holley Terminator X ECU table interpolation
        map_weights = _bilinear_axis_weights(self.map_axis, aligned_state.map_kpa)
        rpm_weights = _bilinear_axis_weights(self.rpm_axis, aligned_state.rpm)
        for m_i, w_m in map_weights:
            for r_i, w_r in rpm_weights:
                cell_w = w_m * w_r
                self.grid[m_i][r_i].add_sample(
                    afr=afr,
                    target_afr=target_afr,
                    cl_comp=cl_comp,
                    learn=learn,
                    base_ve=aligned_state.base_ve,
                    fuel_psi=aligned_state.fuel_psi,
                    diff_fuel_psi=aligned_state.diff_fuel_psi,
                    knock=aligned_state.knock,
                    fp_drop=aligned_state.fp_drop,
                    weight=cell_w,
                )
        self.total_samples_ingested += 1
        self._invalidate_cache()
        return True

    def ingest_datalog(self, file_path: str | Path) -> Dict[str, Any]:
        """Parse an entire .dl or .dlz file and populate the 16x16 VE matrix."""
        parser = HolleyDatalogParser(file_path)
        rows = parser.parse_rows()
        embedded_tune = (parser.format_info or {}).get("embedded_tune") or None
        new_name = Path(file_path).name
        with self._lock:
            if self.total_samples_ingested > 0 and self._loaded_name and self._loaded_name != new_name:
                self._prev_snapshot = self._snapshot()
            self._loaded_name = new_name
            self.reset()
            self.last_source = new_name
            self.last_datalog_embedded_tune = embedded_tune
            for r in rows:
                self._ingest_row_locked(r, allow_cold=False)
            if self.total_samples_ingested == 0 and rows:
                self.reset()
                self.last_source = f"{Path(file_path).name} (cold override)"
                self.last_datalog_embedded_tune = embedded_tune
                for r in rows:
                    self._ingest_row_locked(r, allow_cold=True)
            if self.total_samples_ingested > 0:
                self.save_revision()
            return self.get_matrix_payload()

    def export_holley_tsv(
        self,
        include_learn: bool = True,
        boost_safety_extrapolate: bool = False,
    ) -> str:
        """Tab-delimited 16x16 recommended VE table, ready to paste into Holley's Fuel VE table."""
        return self.get_matrix_payload(
            include_learn=include_learn,
            include_comparison=False,
            boost_safety_extrapolate=boost_safety_extrapolate,
        )["holley_tsv_ve"]

    def _snapshot(self) -> Dict[str, Any]:
        payload = self.get_matrix_payload(include_learn=True, include_comparison=False)
        cells: Dict[str, Dict[str, float]] = {}
        for row in payload["rows"]:
            for c in row["cells"]:
                if c["hits"] > 0:
                    cells[f"{c['map_kpa']}:{c['rpm']}"] = {
                        "raw": c["raw_correction_pct"],
                        "hits": c["hits"],
                    }
        return {"source": self.last_source, "cells": cells}

    def _build_comparison(self, current_cells: Dict[str, Dict[str, float]]) -> Optional[Dict[str, Any]]:
        prev = self._prev_snapshot
        if not prev:
            return None
        shared = [k for k in current_cells if k in prev["cells"]]
        if not shared:
            return {
                "previous_source": prev["source"],
                "current_source": self.last_source,
                "cells_compared": 0,
                "trend": "no_overlap",
                "summary": "The previous and current logs share no VE cells, so they can't be compared.",
            }
        prev_abs = sum(abs(prev["cells"][k]["raw"]) for k in shared) / len(shared)
        now_abs = sum(abs(current_cells[k]["raw"]) for k in shared) / len(shared)
        improved = sum(1 for k in shared if abs(current_cells[k]["raw"]) < abs(prev["cells"][k]["raw"]) - 0.5)
        worsened = sum(1 for k in shared if abs(current_cells[k]["raw"]) > abs(prev["cells"][k]["raw"]) + 0.5)
        delta = now_abs - prev_abs
        if delta < -0.3:
            trend = "improving"
        elif delta > 0.3:
            trend = "worse"
        else:
            trend = "flat"
        return {
            "previous_source": prev["source"],
            "current_source": self.last_source,
            "cells_compared": len(shared),
            "mean_abs_correction_prev_pct": round(prev_abs, 2),
            "mean_abs_correction_now_pct": round(now_abs, 2),
            "cells_improved": improved,
            "cells_worsened": worsened,
            "trend": trend,
            "summary": (
                f"{len(shared)} cells in common: average error {prev_abs:.1f}% -> {now_abs:.1f}% "
                f"({improved} improved, {worsened} worse)."
            ),
        }

    def get_matrix_payload(
        self,
        include_learn: bool = True,
        include_comparison: bool = True,
        boost_safety_extrapolate: bool = False,
    ) -> Dict[str, Any]:
        """Returns the full 16x16 matrix (ordered top-to-bottom from highest MAP down to lowest)."""
        with self._lock:
            return self._get_matrix_payload_locked(
                include_learn=include_learn,
                include_comparison=include_comparison,
                boost_safety_extrapolate=boost_safety_extrapolate,
            )

    def _get_matrix_payload_locked(
        self,
        include_learn: bool = True,
        include_comparison: bool = True,
        boost_safety_extrapolate: bool = False,
    ) -> Dict[str, Any]:
        cache_key = (bool(include_learn), bool(include_comparison), bool(boost_safety_extrapolate), self.last_source)
        cached = self._matrix_cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        rows_out: List[Dict[str, Any]] = []
        cells_touched = 0
        cells_needing_change = 0
        fp_warning_cells = 0
        knock_cells = 0
        cells_with_active_learn = 0
        low_confidence_cells = 0
        limited_cells = 0
        projected_cells = 0
        snapshot_cells: Dict[str, Dict[str, float]] = {}

        spark_table = (
            self.loaded_terx_cal.base_spark_table
            if (self.loaded_terx_cal is not None and self.loaded_terx_cal.base_spark_table)
            else self.custom_spark_table
        )

        for m_idx in range(15, -1, -1):
            map_val = self.map_axis[m_idx]
            row_cells: List[Dict[str, Any]] = []
            for r_idx, rpm_val in enumerate(self.rpm_axis):
                acc = self.grid[m_idx][r_idx]
                default_ve = self.default_base_ve[m_idx][r_idx]
                spark_deg = (
                    round(float(spark_table[m_idx][r_idx]), 1)
                    if spark_table is not None and m_idx < len(spark_table) and r_idx < len(spark_table[m_idx])
                    else None
                )

                if acc.hits == 0 and acc.weight_sum <= 0.0:
                    row_cells.append({
                        "rpm": rpm_val,
                        "map_kpa": map_val,
                        "hits": 0,
                        "base_ve": default_ve,
                        "recommended_ve": default_ve,
                        "correction_pct": 0.0,
                        "raw_correction_pct": 0.0,
                        "confidence": "none",
                        "limited": False,
                        "projected": False,
                        "projected_from_map_kpa": None,
                        "cl_comp_pct": 0.0,
                        "learn_pct": 0.0,
                        "afr_avg": None,
                        "target_afr": None,
                        "fp_warning": False,
                        "knock_deg": 0.0,
                        "spark_deg": spark_deg,
                        "suggested_spark_pull_deg": 0.0,
                    })
                    continue

                cells_touched += 1
                denom = acc.weight_sum if acc.weight_sum > 0.0 else float(max(acc.hits, 1))
                avg_afr = acc.sum_afr / denom
                avg_target = acc.sum_target_afr / denom
                avg_cl = acc.sum_cl_comp / denom
                avg_learn = acc.sum_learn / denom
                avg_base_ve = acc.sum_base_ve / denom
                avg_fp = acc.sum_fuel_psi / denom
                avg_diff_fp = acc.sum_diff_fuel_psi / denom
                avg_knock = acc.sum_knock / denom
                expected_rail_psi = self.base_fuel_psi + ((map_val - 101.325) * 0.145038)

                if abs(avg_learn) >= 0.5:
                    cells_with_active_learn += 1

                afr_err_ratio = (avg_afr - avg_target) / max(avg_target, 0.5)
                learn_mult = (1.0 + (avg_learn / 100.0)) if include_learn else 1.0
                cl_mult = 1.0 + (avg_cl / 100.0)

                if abs(avg_cl) > 0.05 or (include_learn and abs(avg_learn) > 0.05):
                    res_mult = (1.0 + 0.5 * afr_err_ratio) if abs(afr_err_ratio) > 0.01 else 1.0
                    total_mult = (learn_mult * cl_mult * res_mult) - 1.0
                else:
                    total_mult = (learn_mult * (1.0 + afr_err_ratio)) - 1.0

                cl_comp_percent = total_mult * 100.0
                raw_corr_pct = max(-20.0, min(20.0, cl_comp_percent))

                fp_warn = acc.fuel_psi_drop_hits > (denom * 0.25)
                if fp_warn:
                    fp_warning_cells += 1
                    if raw_corr_pct > 0:
                        raw_corr_pct = 0.0

                if avg_knock >= 1.5:
                    knock_cells += 1

                if acc.hits < self.min_hits:
                    confidence = "low"
                    low_confidence_cells += 1
                    clamped_corr_pct = 0.0
                    limited = False
                else:
                    confidence = "medium" if acc.hits < self.min_hits * 3 else "high"
                    clamped_corr_pct = max(-self.max_step_pct, min(self.max_step_pct, raw_corr_pct))
                    limited = abs(raw_corr_pct) > self.max_step_pct + 1e-9
                    if limited:
                        limited_cells += 1

                snapshot_cells[f"{map_val}:{rpm_val}"] = {"raw": raw_corr_pct, "hits": acc.hits}

                if abs(clamped_corr_pct) > self.steady_trim_target_pct:
                    cells_needing_change += 1

                rec_ve = round(avg_base_ve * (1.0 + (clamped_corr_pct / 100.0)), 1)
                rec_ve = max(15.0, min(160.0, rec_ve))

                row_cells.append({
                    "rpm": rpm_val,
                    "map_kpa": map_val,
                    "hits": acc.hits,
                    "base_ve": round(avg_base_ve, 1),
                    "recommended_ve": rec_ve,
                    "correction_pct": round(clamped_corr_pct, 1),
                    "raw_correction_pct": round(raw_corr_pct, 1),
                    "confidence": confidence,
                    "limited": limited,
                    "projected": False,
                    "projected_from_map_kpa": None,
                    "cl_comp_pct": round(avg_cl, 1),
                    "learn_pct": round(avg_learn, 1),
                    "afr_avg": round(avg_afr, 2),
                    "target_afr": round(avg_target, 2),
                    "fuel_psi": round(avg_fp, 1),
                    "expected_rail_psi": round(expected_rail_psi, 1),
                    "diff_fuel_psi": round(avg_diff_fp, 1),
                    "fp_warning": fp_warn,
                    "knock_deg": round(avg_knock, 1),
                    "spark_deg": spark_deg,
                    "suggested_spark_pull_deg": round(min(6.0, avg_knock + 0.5), 1) if avg_knock >= 1.5 else 0.0,
                })

            rows_out.append({
                "map_kpa": map_val,
                "boost_psig": round(max(0.0, (map_val - 101.3) * 0.145038), 1),
                "cells": row_cells,
            })

        # Optional add-only boost safety extrapolation:
        # Carries strictly positive (add-fuel) trims upward into unvisited/low-confidence
        # higher boost rows (> 105 kPa) per RPM column. Never pulls fuel or touches vacuum rows.
        if boost_safety_extrapolate and rows_out:
            num_cols = len(self.rpm_axis)
            for r_idx in range(num_cols):
                carried_pos_pct = 0.0
                carried_from_map: Optional[float] = None
                for row_idx in range(len(rows_out) - 1, -1, -1):
                    row_map = rows_out[row_idx]["map_kpa"]
                    cell = rows_out[row_idx]["cells"][r_idx]
                    if cell["hits"] >= self.min_hits and not cell["fp_warning"] and row_map >= 100:
                        if cell["correction_pct"] > 0.0:
                            carried_pos_pct = float(cell["correction_pct"])
                            carried_from_map = float(row_map)
                        else:
                            carried_pos_pct = 0.0
                            carried_from_map = None
                    elif row_map > 105 and carried_pos_pct > 0.0 and (
                        cell["hits"] == 0 or cell["confidence"] == "low"
                    ):
                        proj_pct = round(min(self.max_step_pct, carried_pos_pct), 1)
                        proj_ve = max(15.0, min(160.0, round(cell["base_ve"] * (1.0 + proj_pct / 100.0), 1)))
                        cell["correction_pct"] = proj_pct
                        cell["recommended_ve"] = proj_ve
                        cell["confidence"] = "projected"
                        cell["projected"] = True
                        cell["projected_from_map_kpa"] = carried_from_map
                        projected_cells += 1

        # Apply any manual Smooth / Nudge VE overrides on top of recommended_ve
        if self.manual_ve_overrides and rows_out:
            for (m_idx, r_idx), override_ve in self.manual_ve_overrides.items():
                row_desc_idx = 15 - m_idx
                if 0 <= row_desc_idx < len(rows_out) and 0 <= r_idx < len(rows_out[row_desc_idx]["cells"]):
                    cell = rows_out[row_desc_idx]["cells"][r_idx]
                    base_ve = max(1.0, float(cell["base_ve"]))
                    cell["recommended_ve"] = round(float(override_ve), 1)
                    cell["correction_pct"] = round(((cell["recommended_ve"] - base_ve) / base_ve) * 100.0, 1)
                    cell["manual_override"] = True

        tsv_ve_lines = [
            "\t".join(f"{c['recommended_ve']:.1f}" for c in row["cells"])
            for row in rows_out
        ]
        tsv_corr_lines = [
            "\t".join(f"{c['correction_pct']:+.1f}" if c["correction_pct"] != 0.0 else "0.0" for c in row["cells"])
            for row in rows_out
        ]
        tsv_spark_lines = (
            [
                "\t".join(f"{c['spark_deg']:.1f}" if c["spark_deg"] is not None else "0.0" for c in row["cells"])
                for row in rows_out
            ]
            if spark_table is not None
            else None
        )

        tune_mismatch_warning: Optional[str] = None
        if self.loaded_terx_path and self.last_datalog_embedded_tune:
            loaded_name = Path(self.loaded_terx_path).name
            if loaded_name.lower() != Path(self.last_datalog_embedded_tune).name.lower():
                tune_mismatch_warning = (
                    f"Datalog '{self.last_source}' was recorded on '{self.last_datalog_embedded_tune}', "
                    f"but '{loaded_name}' is currently loaded. Verify you are not double-applying trims."
                )

        payload = {
            "platform": self.vehicle_spec.get("vehicle", FAIRMONT_PLATFORM_SPEC["vehicle"]),
            "engine": self.vehicle_spec.get("engine", FAIRMONT_PLATFORM_SPEC["engine"]),
            "fuel_unit": "lambda" if (self.total_samples_ingested > 0 and self.lambda_samples > self.total_samples_ingested * 0.5) else "afr",
            "source": self.last_source,
            "last_source": self.last_source,
            "max_step_pct": self.max_step_pct,
            "min_hits": self.min_hits,
            "low_confidence_cells": low_confidence_cells,
            "limited_cells": limited_cells,
            "projected_cells": projected_cells,
            "boost_safety_extrapolate": boost_safety_extrapolate,
            "cells_populated": cells_touched,
            "comparison": self._build_comparison(snapshot_cells) if include_comparison else None,
            "tune_history": self.get_history(),
            "include_learn": include_learn,
            "cells_with_active_learn": cells_with_active_learn,
            "learn_action_notice": (
                "Fuel Learn % is INCLUDED in these VE values. After pasting into Base Fuel VE, click 'Reset Learn Table' in Terminator X.exe so the ECU does not double-apply Learn!"
                if include_learn
                else "Fuel Learn % is EXCLUDED (only Closed-Loop Comp & Wideband AFR error applied). Leave your ECU Fuel Learn table as-is, or use this after clicking 'Transfer Learn to Base'."
            ),
            "base_fuel_psi": self.base_fuel_psi,
            "min_coolant_f": self.min_coolant_f,
            "steady_trim_target_pct": self.steady_trim_target_pct,
            "total_samples": self.total_samples_ingested,
            "filtered_samples": self.filtered_samples,
            "filter_breakdown": {
                "transient_roc_rejected": self.transient_rejected_samples,
                "dfco_rejected": self.dfco_rejected_samples,
                "cold_engine_rejected": self.cold_rejected_samples,
                "enrichment_modifier_rejected": self.enrichment_rejected_samples,
                "sloppy_transbrake_staging_rejected": self.staging_rejected_samples,
            },
            "cells_touched": cells_touched,
            "cells_needing_change": cells_needing_change,
            "fp_warning_cells": fp_warning_cells,
            "knock_cells": knock_cells,
            "rpm_axis": self.rpm_axis,
            "map_axis_desc": list(reversed(self.map_axis)),
            "loaded_terx_path": self.loaded_terx_path,
            "loaded_terx_comment": self.loaded_terx_comment,
            "last_datalog_embedded_tune": self.last_datalog_embedded_tune,
            "tune_mismatch_warning": tune_mismatch_warning,
            "has_spark_table": spark_table is not None,
            "rows": rows_out,
            "holley_tsv_ve": "\r\n".join(tsv_ve_lines),
            "holley_tsv_correction_pct": "\r\n".join(tsv_corr_lines),
            "holley_tsv_spark": "\r\n".join(tsv_spark_lines) if tsv_spark_lines is not None else None,
        }
        self._matrix_cache[cache_key] = payload
        return dict(payload)
