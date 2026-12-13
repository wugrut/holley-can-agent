import type { LiveChannel } from "../types/api";

interface PrePassChecklistProps {
  channels: Record<string, LiveChannel>;
}

interface CheckItem {
  label: string;
  status: "go" | "warn" | "nogo" | "idle";
  detail: string;
}

export function PrePassChecklist({ channels }: PrePassChecklistProps) {
  const clt = channels.coolant_temp?.value;
  const batt = channels.battery_voltage?.value;
  const fp = channels.fuel_pressure?.value;
  const map = channels.map_kpa?.value;
  const afr = channels.afr_avg?.value;
  const faults = Object.values(channels).filter((c) => c.circuit_fault && !c.circuit_fault.healthy);

  const checks: CheckItem[] = [
    {
      label: "COOLANT",
      status:
        clt == null ? "idle" : clt >= 160 && clt <= 215 ? "go" : clt > 220 ? "nogo" : "warn",
      detail: clt == null ? "--" : `${clt.toFixed(0)}°F`,
    },
    {
      label: "BATTERY",
      status: batt == null ? "idle" : batt >= 13.0 ? "go" : batt < 12.2 ? "nogo" : "warn",
      detail: batt == null ? "--" : `${batt.toFixed(1)}V`,
    },
    {
      label: "FUEL RAIL Δ",
      status: (() => {
        if (fp == null) return "idle";
        const manPsi = map != null ? (map - 101.325) * 0.145038 : 0;
        const delta = fp - manPsi;
        if (delta >= 55) return "go";
        if (delta < 52) return "nogo";
        return "warn";
      })(),
      detail: (() => {
        if (fp == null) return "--";
        const manPsi = map != null ? (map - 101.325) * 0.145038 : 0;
        return `${(fp - manPsi).toFixed(1)} PSI`;
      })(),
    },
    {
      label: "WIDEBAND",
      status: afr == null ? "idle" : afr >= 9.0 && afr <= 19.0 ? "go" : "warn",
      detail: afr == null ? "--" : `${afr.toFixed(2)} AFR`,
    },
    {
      label: "SENSORS",
      status:
        Object.keys(channels).length === 0 ? "idle" : faults.length === 0 ? "go" : "nogo",
      detail: faults.length === 0 ? "OK" : `${faults.length} FAULT`,
    },
  ];

  const overall = checks.some((c) => c.status === "nogo")
    ? "nogo"
    : checks.every((c) => c.status === "go")
    ? "go"
    : "warn";

  return (
    <div className={`prepass-bar overall-${overall}`}>
      <span className="prepass-title">
        {overall === "go" ? "🟢 PRE-PASS GO" : overall === "nogo" ? "🔴 PRE-PASS NO-GO" : "🟡 PRE-PASS CHECK"}
      </span>
      <div className="prepass-items">
        {checks.map((c) => (
          <span key={c.label} className={`prepass-chip st-${c.status}`}>
            <strong>{c.label}:</strong> {c.detail}
          </span>
        ))}
      </div>
    </div>
  );
}
