import { useEffect, useState, type FormEvent } from "react";
import { api } from "../services/api";
import type { VeMatrixPayload, VehicleProfileData } from "../types/api";

interface VehicleProfileModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: (profile: VehicleProfileData, matrix?: VeMatrixPayload, message?: string) => void;
}

const EMPTY_PROFILE: VehicleProfileData = {
  vehicle: "Holley Terminator X / X MAX EFI",
  engine: "V8 / EFI Engine",
  camshaft: "Custom / Stock",
  turbo: "NA / Turbo / Supercharged",
  ignition: "Holley EFI Controlled Ignition",
  fuel_system: "58 PSI Base (1:1 Boost-Referenced)",
  transmission: "Manual / Electronic Automatic",
  rear_axle: "3.73:1",
  final_drive_ratio: 3.73,
  tire_diameter_in: 26.0,
  limits: {
    base_fuel_psi: 58.0,
    standard_boost_min_psi: 8.0,
    standard_boost_max_psi: 15.0,
    pump_blend_boost_cut_psi: 17.0,
    max_e85_boost_psi: 20.0,
    max_rpm: 6800,
    min_coolant_f: 160,
  },
};

export function VehicleProfileModal({ open, onClose, onSaved }: VehicleProfileModalProps) {
  const [form, setForm] = useState<VehicleProfileData>(EMPTY_PROFILE);
  const [saveYaml, setSaveYaml] = useState(true);
  const [configPath, setConfigPath] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    setErr(null);
    api
      .getVehicleProfile()
      .then((res) => {
        if (res.profile) setForm(res.profile);
        setConfigPath(res.config_path || "");
      })
      .catch((e) => setErr(String(e)))
      .finally(() => setLoading(false));
  }, [open]);

  if (!open) return null;

  const updateLimit = (key: keyof VehicleProfileData["limits"], val: number) => {
    setForm((prev) => ({
      ...prev,
      limits: { ...prev.limits, [key]: val },
    }));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    try {
      const res = await api.saveVehicleProfile(form, saveYaml);
      onSaved(res.profile, res.matrix, res.message);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="cell-modal" role="dialog" aria-modal="true" aria-label="Vehicle Profile Settings">
      <div className="cell-modal-backdrop" onClick={() => !saving && onClose()} />
      <div className="cell-modal-content tune-picker-content">
        <div className="cell-modal-header tune-picker-header">
          <div className="cell-modal-title-group">
            <span className="modal-icon">🏎️</span>
            <div>
              <h3>Vehicle Profile &amp; Safety Limits</h3>
              <p className="tune-picker-subtitle">
                Updates VE Optimizer, Post-Pull Alerts, and Gemini 4 context live (no restart required).
              </p>
            </div>
          </div>
          <button type="button" className="modal-close-btn" disabled={saving} onClick={onClose}>
            &times;
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="tune-picker-body" style={{ maxHeight: "66vh", overflowY: "auto" }}>
            {loading && <div className="tune-drop-hint">Loading active vehicle profile...</div>}
            {err && <div className="tune-picker-error">⚠️ {err}</div>}

            <div className="startup-grid-2">
              <label className="startup-field startup-span-2">
                <span>Vehicle Name</span>
                <input
                  type="text"
                  value={form.vehicle}
                  onChange={(e) => setForm({ ...form, vehicle: e.target.value })}
                />
              </label>

              <label className="startup-field">
                <span>Engine</span>
                <input
                  type="text"
                  value={form.engine}
                  onChange={(e) => setForm({ ...form, engine: e.target.value })}
                />
              </label>

              <label className="startup-field">
                <span>Camshaft</span>
                <input
                  type="text"
                  value={form.camshaft}
                  onChange={(e) => setForm({ ...form, camshaft: e.target.value })}
                />
              </label>

              <label className="startup-field">
                <span>Induction / Boost</span>
                <input
                  type="text"
                  value={form.turbo}
                  onChange={(e) => setForm({ ...form, turbo: e.target.value })}
                />
              </label>

              <label className="startup-field">
                <span>Transmission</span>
                <input
                  type="text"
                  value={form.transmission}
                  onChange={(e) => setForm({ ...form, transmission: e.target.value })}
                />
              </label>

              <label className="startup-field startup-span-2">
                <span>Fuel System Description</span>
                <input
                  type="text"
                  value={form.fuel_system}
                  onChange={(e) => setForm({ ...form, fuel_system: e.target.value })}
                />
              </label>

              <label className="startup-field">
                <span>Base Fuel Pressure (PSI)</span>
                <input
                  type="number"
                  step={0.5}
                  min={25}
                  max={95}
                  value={form.limits.base_fuel_psi}
                  onChange={(e) => updateLimit("base_fuel_psi", Number(e.target.value) || 58)}
                />
              </label>

              <label className="startup-field">
                <span>Max RPM Redline</span>
                <input
                  type="number"
                  step={100}
                  min={4000}
                  max={10000}
                  value={form.limits.max_rpm}
                  onChange={(e) => updateLimit("max_rpm", Number(e.target.value) || 6800)}
                />
              </label>

              <label className="startup-field">
                <span>Pump Gas Boost Cut (PSI)</span>
                <input
                  type="number"
                  step={0.5}
                  min={0}
                  max={60}
                  value={form.limits.pump_blend_boost_cut_psi}
                  onChange={(e) => updateLimit("pump_blend_boost_cut_psi", Number(e.target.value) || 0)}
                />
              </label>

              <label className="startup-field">
                <span>Max E85 Boost (PSI)</span>
                <input
                  type="number"
                  step={0.5}
                  min={0}
                  max={65}
                  value={form.limits.max_e85_boost_psi}
                  onChange={(e) => updateLimit("max_e85_boost_psi", Number(e.target.value) || 0)}
                />
              </label>

              <label className="startup-field">
                <span>Min Coolant for VE Learn (°F)</span>
                <input
                  type="number"
                  step={5}
                  min={100}
                  max={210}
                  value={form.limits.min_coolant_f}
                  onChange={(e) => updateLimit("min_coolant_f", Number(e.target.value) || 160)}
                />
              </label>

              <label className="startup-field">
                <span>Final Drive Ratio</span>
                <input
                  type="number"
                  step={0.01}
                  min={2.0}
                  max={6.0}
                  value={form.final_drive_ratio}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      final_drive_ratio: Number(e.target.value) || 3.73,
                      rear_axle: `${Number(e.target.value) || 3.73}:1`,
                    })
                  }
                />
              </label>

              <label className="startup-field">
                <span>Rear Tire Diameter (in)</span>
                <input
                  type="number"
                  step={0.1}
                  min={20}
                  max={38}
                  value={form.tire_diameter_in}
                  onChange={(e) => setForm({ ...form, tire_diameter_in: Number(e.target.value) || 26 })}
                />
              </label>
            </div>
          </div>

          <div className="cell-modal-footer tune-picker-footer">
            <label className="toggle-control compact-toggle tune-startup-toggle" title={configPath}>
              <input
                type="checkbox"
                checked={saveYaml}
                onChange={(e) => setSaveYaml(e.target.checked)}
              />
              <span>Save to config.yaml</span>
            </label>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="submit" className="header-btn cta-btn" disabled={saving || loading}>
                {saving ? "⏳ Saving..." : "💾 Apply Profile"}
              </button>
              <button type="button" className="header-btn secondary-btn" disabled={saving} onClick={onClose}>
                Cancel
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
