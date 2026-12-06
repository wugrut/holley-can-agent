"""
vehicle_physics.py — Vehicle profile normalization, 1:1 boost-referenced fuel pressure math,
wideband O2 transport delay estimation, and 4L80E drivetrain/transbrake staging metrics.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional

# ─── Default Vehicle Profile: 1980 Ford Fairmont Turbo LS ────────────────────

FAIRMONT_PLATFORM_SPEC: Dict[str, Any] = {
    "vehicle": "1980 Ford Fairmont 4-Door 'Boxtop' (Fox Platform)",
    "curb_weight_lbs": 3300,
    "rear_axle": "Ford 8.8-inch SN95 (3.73:1 ring & pinion)",
    "final_drive_ratio": 3.73,
    "tire_size": "245/45R17 Drag Radials",
    "tire_diameter_in": 25.85,
    "engine": "GM 4.8L Gen III LS (LM7/LR4)",
    "camshaft": "Elgin E-1840-P Sloppy Stage 2 (228/230 @ .050, .585/.585, 112 LSA) + PAC 1218",
    "turbo": "VS Racing 78/75 on Hooker BlackHeart Manifold + 3in FMIC",
    "ignition": "Stock LS CNP + NGK BR7EF @ 0.022in",
    "fuel_system": "Racetronix 420 LPH + 58 PSI Base (1:1 Boost-Ref) + Siemens Deka 80 lb/hr + Flex Fuel",
    "transmission": "GM 4L80E (Alto Red Eagle, TransGo HD2) + Yank 3600 RPM Stall",
    "gear_ratios_4l80e": {1: 2.48, 2: 1.48, 3: 1.00, 4: 0.75},
    "staging_strategy": "3rd-Gear Mechanical Bind-Up 'Sloppy Transbrake' (3000-3200 RPM, 0-5 deg BTDC)",
    "limits": {
        "base_fuel_psi": 58.0,
        "standard_boost_min_psi": 12.0,
        "standard_boost_max_psi": 15.0,
        "pump_blend_boost_cut_psi": 17.0,   # > 17.0 PSI hard safety threshold on lower ethanol blends
        "max_e85_boost_psi": 20.0,          # 20.0 PSI strictly on high-percentage E85
        "max_rpm": 6800.0,
        "min_coolant_f": 160.0,             # Coolant temp > 160°F required for steady-state VE learning
        "steady_state_trim_target_pct": 2.0,
        "d_tps_threshold_pct_s": 25.0,      # Filter |dTPS/dt| > 25 %/sec
        "d_map_threshold_kpa_s": 65.0,      # Filter |dMAP/dt| > 65 kPa/sec
        "wb_lag_min_ms": 100.0,             # High exhaust velocity wideband O2 transport delay
        "wb_lag_max_ms": 150.0,             # Low exhaust velocity wideband O2 transport delay
    },
}


def normalize_vehicle_spec(raw: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Merges user vehicle configuration (from config.yaml or config.portable.yaml)
    onto FAIRMONT_PLATFORM_SPEC defaults, supporting both nested 'limits' and
    flat legacy keys like 'name', 'rear_axle_ratio', 'target_base_fuel_pressure_psi'.
    """
    spec = copy.deepcopy(FAIRMONT_PLATFORM_SPEC)
    if not raw or not isinstance(raw, dict):
        return spec

    # Flat aliases from config.portable.yaml
    if "name" in raw and "vehicle" not in raw:
        spec["vehicle"] = str(raw["name"])
    if "rear_axle_ratio" in raw and "final_drive_ratio" not in raw:
        spec["final_drive_ratio"] = float(raw["rear_axle_ratio"])

    for key in (
        "vehicle", "curb_weight_lbs", "rear_axle", "final_drive_ratio",
        "tire_size", "tire_diameter_in", "engine", "camshaft", "turbo",
        "ignition", "fuel_system", "transmission", "gear_ratios_4l80e",
        "staging_strategy",
    ):
        if key in raw and raw[key] is not None:
            spec[key] = raw[key]

    limits = spec["limits"]
    if isinstance(raw.get("limits"), dict):
        limits.update(raw["limits"])

    # Flat limit aliases
    alias_map = {
        "target_base_fuel_pressure_psi": "base_fuel_psi",
        "pump_blend_boost_cut_psi": "pump_blend_boost_cut_psi",
        "max_e85_boost_psi": "max_e85_boost_psi",
        "max_rpm": "max_rpm",
        "min_ve_learn_coolant_f": "min_coolant_f",
    }
    for src_k, dst_k in alias_map.items():
        if src_k in raw and raw[src_k] is not None:
            limits[dst_k] = float(raw[src_k])

    boost_range = raw.get("standard_boost_range_psi")
    if isinstance(boost_range, (list, tuple)) and len(boost_range) == 2:
        limits["standard_boost_min_psi"] = float(boost_range[0])
        limits["standard_boost_max_psi"] = float(boost_range[1])

    return spec


# Standard 16x16 3-Bar Turbo LS Breakpoints (500 to 7000 RPM vs 20 to 260 kPa MAP)
RPM_AXIS: List[int] = [
    500, 800, 1200, 1600, 2000, 2400, 2800, 3200,
    3600, 4000, 4500, 5000, 5500, 6000, 6500, 7000,
]

MAP_AXIS: List[int] = [
    20, 30, 40, 50, 60, 70, 80, 90,
    100, 115, 130, 150, 175, 200, 230, 260,
]


def _nearest_index(axis: List[int], val: float) -> int:
    best_i = 0
    best_dist = abs(val - axis[0])
    for i in range(1, len(axis)):
        d = abs(val - axis[i])
        if d < best_dist:
            best_dist = d
            best_i = i
    return best_i


def compute_manifold_referenced_fuel_metrics(
    fuel_psi_gauge: float,
    map_kpa: float,
    baro_kpa: float = 101.325,
    base_fuel_psi: float = 58.0,
) -> Dict[str, float | bool]:
    """
    Computes 1:1 manifold/boost-referenced fuel pressure metrics for a single sample.

    With a 1:1 vacuum/boost-referenced regulator set to base_fuel_psi (hose off):
      - Manifold Gauge Pressure (PSIG) = (MAP_kPa - Baro_kPa) * 0.145038
      - Expected Rail Gauge Pressure (PSIG) = base_fuel_psi + Manifold_PSIG
      - Injector Differential Pressure (dP_inj) = Rail_PSIG - Manifold_PSIG
      - Injector Flow Ratio = sqrt(dP_inj / base_fuel_psi)
    """
    baro = baro_kpa if baro_kpa > 50.0 else 101.325
    manifold_psig = (map_kpa - baro) * 0.145038
    expected_rail_psig = base_fuel_psi + manifold_psig

    sensor_active = fuel_psi_gauge >= 15.0
    if sensor_active:
        diff_psi = fuel_psi_gauge - manifold_psig
        dp_error_psi = diff_psi - base_fuel_psi
        flow_ratio = math.sqrt(max(10.0, diff_psi) / base_fuel_psi)
        fp_drop = dp_error_psi < -6.0
    else:
        diff_psi = base_fuel_psi
        dp_error_psi = 0.0
        flow_ratio = 1.0
        fp_drop = False

    return {
        "manifold_psig": round(manifold_psig, 2),
        "expected_rail_psig": round(expected_rail_psig, 2),
        "rail_psig": round(fuel_psi_gauge, 2),
        "differential_psi": round(diff_psi, 2),
        "dp_error_psi": round(dp_error_psi, 2),
        "injector_flow_ratio": round(flow_ratio, 4),
        "fp_drop": fp_drop,
    }


def estimate_wideband_transport_delay_s(rpm: float, map_kpa: float) -> float:
    """
    Computes wideband O2 sensor exhaust transport delay (100ms to 150ms) as a function
    of exhaust gas velocity proxy (RPM * MAP_kPa).
    """
    flow_proxy = max(0.0, rpm * map_kpa)
    norm = max(0.0, min(1.0, (flow_proxy - 40_000.0) / 1_200_000.0))
    return round(0.150 - (0.050 * norm), 4)


def is_sloppy_transbrake_staging(row: Dict[str, float]) -> bool:
    """
    Detects when the 4L80E is engaged in the 3rd-gear mechanical bind-up
    "Sloppy Transbrake" staging strategy (2-step limiter + timing retard while stationary).
    """
    if (
        row.get("trans_brake_status", 0.0) > 0.5
        or row.get("launch_status", 0.0) > 0.5
        or row.get("rev_limit_1", 0.0) > 0.5
        or row.get("staging_input_1", 0.0) > 0.5
    ):
        return True

    gear = int(round(row.get("trans_gear", 0.0)))
    speed = row.get("vehicle_speed", 0.0)
    rpm = row.get("rpm", 0.0)
    timing = row.get("ignition_timing", 20.0)
    tps = row.get("tps", 0.0)

    if speed < 3.0 and 2700.0 <= rpm <= 3550.0:
        if gear == 3 and (tps >= 40.0 or timing <= 7.0):
            return True
        if tps >= 65.0 and -5.0 <= timing <= 6.5:
            return True
    return False


def compute_4l80e_converter_metrics(
    row: Dict[str, float],
    vehicle_spec: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Evaluates GM 4L80E gear state, TCC lockup bit, and converter slip %
    using the active vehicle's gear ratios, rear axle ratio, and tire diameter.
    """
    spec = normalize_vehicle_spec(vehicle_spec)
    gear = int(round(row.get("trans_gear", 0.0)))
    rpm = row.get("rpm", 0.0)
    mph = row.get("vehicle_speed", 0.0)
    input_rpm = row.get("input_speed", 0.0)
    tcc_dc = row.get("tcc_status", 0.0)
    lockup_bit = row.get("lockup_status", 0.0) > 0.5 or tcc_dc >= 85.0

    gear_ratios = spec.get("gear_ratios_4l80e", FAIRMONT_PLATFORM_SPEC["gear_ratios_4l80e"])
    gear_ratio = gear_ratios.get(gear, 1.00)
    final_drive = float(spec.get("final_drive_ratio", FAIRMONT_PLATFORM_SPEC["final_drive_ratio"]))
    tire_dia = float(spec.get("tire_diameter_in", FAIRMONT_PLATFORM_SPEC["tire_diameter_in"]))

    if input_rpm > 100.0:
        turbine_rpm = input_rpm
    elif mph > 3.0 and gear in gear_ratios:
        turbine_rpm = (mph * gear_ratio * final_drive * 336.135) / tire_dia
    else:
        turbine_rpm = 0.0

    if rpm > 1000.0 and turbine_rpm > 100.0 and rpm >= turbine_rpm:
        slip_rpm = rpm - turbine_rpm
        slip_pct = (slip_rpm / rpm) * 100.0
    else:
        slip_rpm = 0.0
        slip_pct = 0.0

    return {
        "gear": gear,
        "converter_locked": bool(lockup_bit),
        "tcc_duty_pct": round(tcc_dc, 1),
        "turbine_rpm": round(turbine_rpm, 0),
        "converter_slip_rpm": round(slip_rpm, 0),
        "converter_slip_pct": round(slip_pct, 1),
        "sloppy_transbrake_active": is_sloppy_transbrake_staging(row),
    }
