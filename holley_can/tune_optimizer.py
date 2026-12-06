"""
tune_optimizer.py — Backwards-compatible facade re-exporting the modular holley_can.tuning package.
"""

from .tuning import (
    FAIRMONT_PLATFORM_SPEC,
    MAP_AXIS,
    RPM_AXIS,
    AutoHandoffWatcher,
    PostPullDetector,
    VECellAccumulator,
    VETableOptimizer,
    build_safety_alerts,
    compare_scorecards,
    compute_4l80e_converter_metrics,
    compute_manifold_referenced_fuel_metrics,
    estimate_wideband_transport_delay_s,
    is_sloppy_transbrake_staging,
    normalize_vehicle_spec,
    worst_alert_level,
)

__all__ = [
    "FAIRMONT_PLATFORM_SPEC",
    "MAP_AXIS",
    "RPM_AXIS",
    "normalize_vehicle_spec",
    "compute_manifold_referenced_fuel_metrics",
    "estimate_wideband_transport_delay_s",
    "is_sloppy_transbrake_staging",
    "compute_4l80e_converter_metrics",
    "VECellAccumulator",
    "VETableOptimizer",
    "build_safety_alerts",
    "worst_alert_level",
    "compare_scorecards",
    "PostPullDetector",
    "AutoHandoffWatcher",
]
