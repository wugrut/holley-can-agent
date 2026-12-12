import type { GaugeConfig, PresetKey } from "../types/api";

export const DASH_PRESETS: Record<Exclude<PresetKey, "custom">, GaugeConfig[]> = {
  drag: [
    { id: "d1", channel: "rpm", label: "ENGINE RPM", unit: "RPM", type: "dial", size: "normal", min: 0, max: 7500, warn: 6200, danger: 6700 },
    { id: "d2", channel: "boost_psig", label: "BOOST PRESSURE", unit: "PSI", type: "dial", size: "normal", min: -10, max: 22, warn: 15, danger: 17 },
    { id: "d3", channel: "fuel_pressure", label: "FUEL RAIL PSI", unit: "PSI", type: "bar", size: "normal", min: 30, max: 90, warn: 53, danger: 48, target: 58 },
    { id: "d4", channel: "afr_avg", label: "WIDEBAND AFR", unit: "AFR", type: "bar", size: "normal", min: 10, max: 16, warn: 12.2, danger: 12.8, target: 11.5 },
    { id: "d5", channel: "ignition_timing", label: "IGNITION TIMING", unit: "°", type: "stat", size: "normal", min: -5, max: 45 },
    { id: "d6", channel: "knock_retard", label: "KNOCK RETARD", unit: "°", type: "chart", size: "normal", min: 0, max: 10, warn: 1.5, danger: 3.0 },
    { id: "d7", channel: "coolant_temp", label: "COOLANT TEMP", unit: "°F", type: "stat", size: "normal", min: 100, max: 240, warn: 205, danger: 220 },
    { id: "d8", channel: "trans_temp", label: "4L80E TRANS TEMP", unit: "°F", type: "stat", size: "normal", min: 100, max: 250, warn: 205, danger: 225 },
  ],
  street: [
    { id: "s1", channel: "rpm", label: "ENGINE RPM", unit: "RPM", type: "dial", size: "normal", min: 0, max: 7000, warn: 6000, danger: 6600 },
    { id: "s2", channel: "vehicle_speed", label: "VEHICLE SPEED", unit: "MPH", type: "dial", size: "normal", min: 0, max: 160 },
    { id: "s3", channel: "coolant_temp", label: "COOLANT TEMP", unit: "°F", type: "bar", size: "normal", min: 100, max: 240, warn: 205, danger: 220 },
    { id: "s4", channel: "oil_pressure", label: "OIL PRESSURE", unit: "PSI", type: "bar", size: "normal", min: 0, max: 90, warn: 25, danger: 18 },
    { id: "s5", channel: "trans_temp", label: "TRANS TEMP", unit: "°F", type: "stat", size: "normal", min: 100, max: 240, warn: 200, danger: 220 },
    { id: "s6", channel: "battery_voltage", label: "BATTERY", unit: "V", type: "stat", size: "normal", min: 10, max: 16, warn: 13.0, danger: 12.2 },
    { id: "s7", channel: "afr_avg", label: "WIDEBAND AFR", unit: "AFR", type: "chart", size: "wide", min: 10, max: 17, target: 14.2 },
  ],
  dyno: [
    { id: "y1", channel: "map_kpa", label: "MANIFOLD MAP", unit: "kPa", type: "dial", size: "normal", min: 20, max: 260, warn: 205, danger: 225 },
    { id: "y2", channel: "afr_avg", label: "MEASURED AFR", unit: "AFR", type: "bar", size: "normal", min: 10, max: 16, target: 11.5 },
    { id: "y3", channel: "target_afr", label: "TARGET AFR", unit: "AFR", type: "stat", size: "normal", min: 10, max: 16 },
    { id: "y4", channel: "closed_loop_comp", label: "CLOSED LOOP %", unit: "%", type: "bar", size: "normal", min: -25, max: 25, warn: 10, danger: 18 },
    { id: "y5", channel: "current_learn", label: "FUEL LEARN %", unit: "%", type: "stat", size: "normal", min: -25, max: 25 },
    { id: "y6", channel: "injector_duty", label: "INJECTOR DUTY", unit: "%", type: "bar", size: "normal", min: 0, max: 100, warn: 80, danger: 90 },
    { id: "y7", channel: "iat", label: "INTAKE AIR TEMP", unit: "°F", type: "chart", size: "wide", min: 40, max: 220, warn: 145, danger: 175 },
  ],
  diagnostics: [
    { id: "x1", channel: "tps", label: "THROTTLE POS", unit: "%", type: "bar", size: "normal", min: 0, max: 100 },
    { id: "x2", channel: "map_kpa", label: "MAP SENSOR", unit: "kPa", type: "stat", size: "normal", min: 0, max: 300 },
    { id: "x3", channel: "coolant_temp", label: "CTS SENSOR", unit: "°F", type: "stat", size: "normal", min: -20, max: 260 },
    { id: "x4", channel: "iat", label: "MAT / IAT SENSOR", unit: "°F", type: "stat", size: "normal", min: -20, max: 260 },
    { id: "x5", channel: "fuel_pressure", label: "FUEL PSI SENSOR", unit: "PSI", type: "stat", size: "normal", min: 0, max: 100 },
    { id: "x6", channel: "oil_pressure", label: "OIL PSI SENSOR", unit: "PSI", type: "stat", size: "normal", min: 0, max: 100 },
    { id: "x7", channel: "battery_voltage", label: "SYSTEM VOLTAGE", unit: "V", type: "chart", size: "wide", min: 9, max: 16, warn: 13.0, danger: 12.0 },
  ],
};

const LEGACY_CHANNEL_MIGRATION: Record<string, string> = {
  timing: "ignition_timing",
  speed_mph: "vehicle_speed",
  battery_v: "battery_voltage",
  cl_comp: "closed_loop_comp",
  learn_status: "current_learn",
  inj_duty_cycle: "injector_duty",
};

const CUSTOM_STORAGE_KEY = "holley_copilot_custom_gauges_v1";

export function loadCustomPreset(): GaugeConfig[] {
  try {
    const raw = localStorage.getItem(CUSTOM_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return (parsed as GaugeConfig[]).map((g) => ({
          ...g,
          channel: LEGACY_CHANNEL_MIGRATION[g.channel] || g.channel,
        }));
      }
    }
  } catch {
    // Fallback to drag preset
  }
  return DASH_PRESETS.drag;
}

export function saveCustomPreset(gauges: GaugeConfig[]): void {
  localStorage.setItem(CUSTOM_STORAGE_KEY, JSON.stringify(gauges));
}
