"""
post_pull.py — Post-pull WOT detection, scorecard generation, safety alerts, and pull comparisons.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from .vehicle_physics import (
    FAIRMONT_PLATFORM_SPEC,
    compute_4l80e_converter_metrics,
    compute_manifold_referenced_fuel_metrics,
    is_sloppy_transbrake_staging,
    normalize_vehicle_spec,
)

_ALERT_RANK = {"info": 0, "warning": 1, "critical": 2}


def build_safety_alerts(card: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Derives explicit, worst-first safety alerts from a pull scorecard.
    """
    alerts: List[Dict[str, str]] = []

    def add(level: str, code: str, message: str) -> None:
        alerts.append({"level": level, "code": code, "message": message})

    boost = float(card.get("peak_boost_psig", 0.0) or 0.0)
    afr_err = float(card.get("afr_error", 0.0) or 0.0)
    if boost >= 1.0 and afr_err >= 0.5:
        add(
            "critical" if afr_err >= 0.8 else "warning",
            "lean_under_boost",
            f"LEAN UNDER BOOST: AFR averaged {afr_err:+.2f} leaner than target at up to {boost:.1f} psi. "
            "Do not increase boost or timing until this is fixed.",
        )

    diff = card.get("min_differential_fuel_psi")
    base_fp = float(card.get("base_fuel_psi", 58.0) or 58.0)
    if diff is not None and diff < (base_fp - 3.0):
        add(
            "critical" if diff < (base_fp - 6.0) else "warning",
            "fuel_pressure_low",
            f"FUEL PRESSURE: injector differential fell to {diff:.1f} psi (target {base_fp:.0f}). "
            "Check pump voltage/flow, filter and the regulator boost reference line before adding VE.",
        )

    knock = float(card.get("max_knock_retard_deg", 0.0) or 0.0)
    if knock >= 1.5:
        add(
            "critical" if knock >= 4.0 else "warning",
            "knock",
            f"KNOCK: retard reached {knock:.1f} degrees. Check fuel quality/ethanol %, IAT and plugs before pulling timing.",
        )

    if card.get("peak_boost_psig", 0.0) > card.get("boost_limit_psi", 17.0):
        add(
            "critical",
            "overboost",
            f"OVERBOOST: {boost:.1f} psi exceeds the {card.get('boost_limit_psi', 17.0):.0f} psi limit for this fuel.",
        )

    max_rpm_limit = float(card.get("max_rpm_limit", 6800.0) or 6800.0)
    if card.get("peak_rpm", 0.0) > max_rpm_limit:
        add("critical", "overrev", f"OVER-REV: {card.get('peak_rpm', 0.0):.0f} RPM exceeded the {max_rpm_limit:.0f} RPM limit.")

    duty = float(card.get("max_injector_duty_pct", 0.0) or 0.0)
    if duty >= 85.0:
        add(
            "critical" if duty >= 92.0 else "warning",
            "injector_duty",
            f"INJECTOR DUTY: injectors reached {duty:.1f}% duty. Little headroom left for more boost.",
        )

    bank_delta = float(card.get("max_bank_afr_delta", 0.0) or 0.0)
    if boost >= 1.0 and bank_delta >= 0.5:
        add(
            "critical" if bank_delta >= 0.9 else "warning",
            "bank_imbalance",
            f"BANK IMBALANCE: Bank 1 vs Bank 2 wideband diverged by {bank_delta:.2f} AFR under boost. "
            "Check for a weak injector, pre-turbo exhaust leak, or intake distribution skew.",
        )

    alerts.sort(key=lambda a: -_ALERT_RANK[a["level"]])
    return alerts


def worst_alert_level(alerts: List[Dict[str, str]]) -> str:
    return max((a["level"] for a in alerts), key=lambda lv: _ALERT_RANK[lv], default="info")


def compare_scorecards(current: Dict[str, Any], previous: Dict[str, Any]) -> Dict[str, Any]:
    """Pull-to-pull deltas (current minus previous) for the headline numbers."""
    def delta(key: str) -> Optional[float]:
        a, b = current.get(key), previous.get(key)
        if a is None or b is None:
            return None
        return round(float(a) - float(b), 2)

    def _afr_trend() -> Optional[bool]:
        if "afr_error" not in current or "afr_error" not in previous:
            return None
        a, b = abs(current["afr_error"]), abs(previous["afr_error"])
        if a < b - 0.02:
            return True
        if a > b + 0.02:
            return False
        return None

    return {
        "previous_log": previous.get("log_name"),
        "current_log": current.get("log_name"),
        "peak_boost_psig": delta("peak_boost_psig"),
        "peak_rpm": delta("peak_rpm"),
        "afr_error": delta("afr_error"),
        "min_differential_fuel_psi": delta("min_differential_fuel_psi"),
        "max_knock_retard_deg": delta("max_knock_retard_deg"),
        "max_injector_duty_pct": delta("max_injector_duty_pct"),
        "afr_error_improved": _afr_trend(),
    }


class PostPullDetector:
    """
    Automatically detects when a WOT pull starts and finishes, auditing peak RPM,
    boost vs fuel-blend limits, 1:1 boost-referenced fuel differential pressure,
    and 4L80E converter slip / transbrake staging.
    """

    def __init__(
        self,
        base_fuel_psi: Optional[float] = None,
        vehicle_spec: Optional[Dict[str, Any]] = None,
    ):
        self.vehicle_spec: Dict[str, Any] = normalize_vehicle_spec(vehicle_spec)
        spec_limits = self.vehicle_spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
        self.base_fuel_psi = (
            float(base_fuel_psi)
            if base_fuel_psi is not None
            else float(spec_limits.get("base_fuel_psi", 58.0))
        )
        self._in_pull = False
        self._pull_start_ts = 0.0
        self._pull_samples: List[Dict[str, float]] = []
        self.recent_scorecards: List[Dict[str, Any]] = []

    def update_vehicle_spec(self, vehicle_spec: Dict[str, Any]) -> None:
        """Update active vehicle profile and base fuel pressure live."""
        self.vehicle_spec = normalize_vehicle_spec(vehicle_spec)
        spec_limits = self.vehicle_spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
        self.base_fuel_psi = float(spec_limits.get("base_fuel_psi", self.base_fuel_psi))

    def on_snapshot(self, snap: Dict[str, float]) -> Optional[Dict[str, Any]]:
        tps = snap.get("tps", 0.0)
        rpm = snap.get("rpm", 0.0)
        now = time.time()

        if not self._in_pull:
            if tps >= 75.0 and rpm >= 2200.0:
                self._in_pull = True
                self._pull_start_ts = now
                self._pull_samples = [dict(snap)]
            return None

        if tps >= 65.0:
            self._pull_samples.append(dict(snap))
            return None

        self._in_pull = False
        if len(self._pull_samples) < 4:
            self._pull_samples.clear()
            return None

        card = self.build_scorecard(self._pull_samples, duration_s=max(0.5, now - self._pull_start_ts))
        self._pull_samples.clear()
        self.recent_scorecards.insert(0, card)
        del self.recent_scorecards[10:]
        return card

    def build_scorecard(self, samples: List[Dict[str, float]], duration_s: float = 0.0) -> Dict[str, Any]:
        peak_rpm = max(s.get("rpm", 0.0) for s in samples)
        peak_map = max(s.get("map_kpa", 100.0) for s in samples)
        baro = samples[0].get("baro_kpa", 101.325) or 101.325
        peak_boost = max(0.0, (peak_map - baro) * 0.145038)

        avg_afr = sum(s.get("afr_avg") or s.get("afr_left") or 12.5 for s in samples) / len(samples)
        avg_target = sum(s.get("target_afr", 12.5) for s in samples) / len(samples)
        afr_error = avg_afr - avg_target

        avg_cl = sum(s.get("closed_loop_comp", 0.0) for s in samples) / len(samples)
        avg_learn = sum(s.get("current_learn", 0.0) for s in samples) / len(samples)
        max_duty = max(s.get("injector_duty", 0.0) for s in samples)
        max_knock = max(s.get("knock_retard", 0.0) for s in samples)
        ethanol_pct = max((s.get("ethanol_pct", 0.0) for s in samples), default=0.0)
        bank_deltas = [
            abs(float(s["afr_left"]) - float(s["afr_right"]))
            for s in samples
            if 8.0 <= float(s.get("afr_left") or 0.0) <= 20.0
            and 8.0 <= float(s.get("afr_right") or 0.0) <= 20.0
        ]
        max_bank_delta = max(bank_deltas, default=0.0)

        fp_evals = []
        for s in samples:
            s_map = s.get("map_kpa", 101.325)
            s_baro = s.get("baro_kpa", baro) or baro
            s_man_psi = (s_map - s_baro) * 0.145038
            raw_fp = s.get("fuel_pressure")
            s_fp = float(raw_fp) if (raw_fp is not None and raw_fp > 0.0) else (self.base_fuel_psi + s_man_psi)
            m = compute_manifold_referenced_fuel_metrics(
                fuel_psi_gauge=s_fp,
                map_kpa=s_map,
                baro_kpa=s_baro,
                base_fuel_psi=self.base_fuel_psi,
            )
            fp_evals.append((s_map, s_fp, float(m["differential_psi"]), bool(m["fp_drop"])))

        min_diff_fp = min(x[2] for x in fp_evals)
        peak_map_eval = max(fp_evals, key=lambda x: x[0])
        fp_at_peak_boost = peak_map_eval[1]
        min_fp = min(x[1] for x in fp_evals)

        staging_rows = [s for s in samples if is_sloppy_transbrake_staging(s)]
        high_rpm_rows = [s for s in samples if s.get("rpm", 0.0) >= 4800.0 and s.get("vehicle_speed", 0.0) > 25.0]
        if high_rpm_rows:
            conv_metrics = [compute_4l80e_converter_metrics(s, vehicle_spec=self.vehicle_spec) for s in high_rpm_rows]
            avg_slip_pct = sum(m["converter_slip_pct"] for m in conv_metrics) / len(conv_metrics)
            peak_mph = max(s.get("vehicle_speed", 0.0) for s in samples)
            top_gear = max(int(round(s.get("trans_gear", 3))) for s in high_rpm_rows)
        else:
            avg_slip_pct = 0.0
            peak_mph = max((s.get("vehicle_speed", 0.0) for s in samples), default=0.0)
            top_gear = max((int(round(s.get("trans_gear", 0))) for s in samples), default=0)

        expected_fp = self.base_fuel_psi + peak_boost
        fp_ok = not any(x[3] for x in fp_evals)

        limits = self.vehicle_spec.get("limits", FAIRMONT_PLATFORM_SPEC["limits"])
        pump_cut = float(limits.get("pump_blend_boost_cut_psi", 17.0))
        e85_max = float(limits.get("max_e85_boost_psi", 20.0))
        max_rpm_limit = float(limits.get("max_rpm", 6800.0))
        boost_limit_psi = e85_max if ethanol_pct >= 65.0 else pump_cut
        overboost = peak_boost > boost_limit_psi
        overrev = peak_rpm > max_rpm_limit

        verdict_parts: List[str] = [
            f"Pull to {int(round(peak_rpm))} RPM"
            + (f" at {peak_boost:.1f} psi boost" if peak_boost >= 1.0 else f" ({peak_map:.0f} kPa MAP)")
            + (f" ({peak_mph:.0f} mph, Gear {top_gear})." if peak_mph > 5.0 else ".")
        ]
        severity = "info"

        if staging_rows:
            stg_rpm = sum(s.get("rpm", 0.0) for s in staging_rows) / len(staging_rows)
            stg_timing = min(s.get("ignition_timing", 5.0) for s in staging_rows)
            verdict_parts.append(
                f"3rd-Gear Sloppy Transbrake staged cleanly at {stg_rpm:.0f} RPM ({stg_timing:.1f}° BTDC)."
            )

        if overboost:
            severity = "critical"
            verdict_parts.append(
                f"OVERBOOST ALERT: {peak_boost:.1f} psi exceeds {boost_limit_psi:.0f} psi safety limit!"
            )
        if overrev:
            severity = "critical"
            verdict_parts.append(f"OVER-REV: {peak_rpm:.0f} RPM exceeded {max_rpm_limit:.0f} RPM limit!")
        if not fp_ok:
            severity = "critical"
            verdict_parts.append(
                f"WARNING: 1:1 boost-referenced differential fuel pressure sagged to {min_diff_fp:.1f} psi (Rail {fp_at_peak_boost:.1f} vs {expected_fp:.1f} psi expected @ peak boost). Do NOT add VE!"
            )
        if max_duty >= 85.0:
            severity = "warning" if severity != "critical" else "critical"
            verdict_parts.append(f"Injectors reached {max_duty:.1f}% duty cycle.")
        if max_knock >= 1.5:
            severity = "warning" if severity != "critical" else "critical"
            verdict_parts.append(f"Knock retard reached {max_knock:.1f}°—pull 2° timing in peak torque cells.")
        if abs(avg_cl) > 2.0 or abs(avg_learn) > 2.0 or abs(afr_error) >= 0.4:
            if severity == "info":
                severity = "warning"
            direction = "rich" if (avg_cl + avg_learn < -2.0 or afr_error < -0.3) else "lean"
            verdict_parts.append(
                f"WOT fueling is {direction} (AFR {avg_afr:.2f} vs {avg_target:.2f}, CL/Learn {avg_cl + avg_learn:+.1f}%). Click Copy 16x16 VE Table."
            )
        else:
            verdict_parts.append(f"WOT AFR tracked {avg_afr:.2f} (Target {avg_target:.2f}) within ±2% steady target.")

        step = max(1, len(samples) // 60)
        t0 = samples[0].get("timestamp_s", 0.0) or samples[0].get("timestamp", 0.0)
        trace: List[Dict[str, Any]] = []
        for i in range(0, len(samples), step):
            s_row = samples[i]
            cur_t = s_row.get("timestamp_s", 0.0) or s_row.get("timestamp", 0.0)
            s_map = s_row.get("map_kpa", 101.325)
            s_boost = max(0.0, (s_map - baro) * 0.145038)
            s_afr = s_row.get("afr_avg") or s_row.get("afr_left") or 12.5
            s_tafr = s_row.get("target_afr", 12.5)
            raw_fp = s_row.get("fuel_pressure")
            s_man_psi = (s_map - baro) * 0.145038
            s_fp = float(raw_fp) if (raw_fp is not None and raw_fp > 0.0) else (self.base_fuel_psi + s_man_psi)
            s_diff_fp = s_fp - s_man_psi
            trace.append({
                "t": round(max(0.0, cur_t - t0), 2),
                "rpm": round(s_row.get("rpm", 0.0)),
                "boost": round(s_boost, 1),
                "afr": round(s_afr, 2),
                "target_afr": round(s_tafr, 2),
                "diff_fp": round(s_diff_fp, 1),
                "knock": round(s_row.get("knock_retard", 0.0), 1),
            })

        card = {
            "timestamp": time.time(),
            "duration_s": round(duration_s, 1),
            "trace": trace,
            "base_fuel_psi": self.base_fuel_psi,
            "max_rpm_limit": max_rpm_limit,
            "peak_rpm": round(peak_rpm, 0),
            "peak_map_kpa": round(peak_map, 1),
            "peak_boost_psig": round(peak_boost, 1),
            "boost_limit_psi": boost_limit_psi,
            "ethanol_pct": round(ethanol_pct, 1),
            "avg_afr": round(avg_afr, 2),
            "target_afr": round(avg_target, 2),
            "afr_error": round(afr_error, 2),
            "avg_cl_comp_pct": round(avg_cl, 1),
            "avg_learn_pct": round(avg_learn, 1),
            "min_fuel_pressure_psi": round(min_fp, 1),
            "fp_at_peak_boost_psi": round(fp_at_peak_boost, 1),
            "min_differential_fuel_psi": round(min_diff_fp, 1),
            "expected_fuel_pressure_psi": round(expected_fp, 1),
            "fuel_pressure_ok": fp_ok,
            "max_injector_duty_pct": round(max_duty, 1),
            "max_knock_retard_deg": round(max_knock, 1),
            "max_bank_afr_delta": round(max_bank_delta, 2),
            "top_gear_4l80e": top_gear,
            "peak_mph": round(peak_mph, 1),
            "yank_3600_avg_slip_pct": round(avg_slip_pct, 1),
            "sloppy_transbrake_samples": len(staging_rows),
            "severity": severity,
            "verdict": " ".join(verdict_parts),
        }
        alerts = build_safety_alerts(card)
        card["safety_alerts"] = alerts
        card["safety_level"] = worst_alert_level(alerts)
        return card
