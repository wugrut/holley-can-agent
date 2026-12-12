import type { VeCell } from "../types/api";

interface CellDetailModalProps {
  cell: VeCell | null;
  onClose: () => void;
  onAskGemini: (prompt: string) => void;
}

export function CellDetailModal({ cell, onClose, onAskGemini }: CellDetailModalProps) {
  if (!cell) return null;

  const askPrompt = `Analyze VE cell at ${cell.map_kpa} kPa / ${cell.rpm} RPM: Base VE=${cell.base_ve.toFixed(1)}, Recommended=${cell.recommended_ve.toFixed(1)} (${cell.correction_pct >= 0 ? "+" : ""}${cell.correction_pct.toFixed(1)}%), hits=${cell.hits}, AFR=${cell.afr_avg ?? "n/a"} vs target=${cell.target_afr ?? "n/a"}.`;

  return (
    <div className="cell-modal">
      <div className="cell-modal-backdrop" onClick={onClose} />
      <div className="cell-modal-content">
        <div className="cell-modal-header">
          <div className="cell-modal-title-group">
            <span className="modal-icon">🎯</span>
            <h3>
              {cell.map_kpa} kPa @ {cell.rpm} RPM
            </h3>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose}>
            &times;
          </button>
        </div>
        <div className="cell-modal-body">
          <div className="modal-metrics-grid">
            <div className="modal-card">
              <span className="modal-card-label">BASE VE</span>
              <span className="modal-card-val">{cell.base_ve.toFixed(1)}</span>
            </div>
            <div className="modal-card highlight">
              <span className="modal-card-label">RECOMMENDED VE</span>
              <span className="modal-card-val green">{cell.recommended_ve.toFixed(1)}</span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">APPLIED TRIM</span>
              <span className="modal-card-val">
                {cell.correction_pct >= 0 ? "+" : ""}
                {cell.correction_pct.toFixed(1)}%
              </span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">MEASURED ERROR</span>
              <span className="modal-card-val">
                {cell.raw_correction_pct >= 0 ? "+" : ""}
                {cell.raw_correction_pct.toFixed(1)}%
              </span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">STEADY SAMPLES</span>
              <span className="modal-card-val">{cell.hits}</span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">CONFIDENCE</span>
              <span className="modal-card-val">{cell.confidence.toUpperCase()}</span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">AFR / TARGET</span>
              <span className="modal-card-val">
                {cell.afr_avg != null ? cell.afr_avg.toFixed(2) : "--"} /{" "}
                {cell.target_afr != null ? cell.target_afr.toFixed(2) : "--"}
              </span>
            </div>
            <div className="modal-card">
              <span className="modal-card-label">FUEL RAIL DELTA</span>
              <span className="modal-card-val">
                {cell.diff_fuel_psi != null ? `${cell.diff_fuel_psi.toFixed(1)} PSI` : "--"}
              </span>
            </div>
          </div>
          {cell.projected && (
            <div className="modal-advice-box">
              🛡️ Add-Only Boost Safety Projection: carried +{cell.correction_pct.toFixed(1)}% fuel
              upward from measured {cell.projected_from_map_kpa ?? "lower"} kPa boost row so an
              unexpected boost spike lands safely rich.
            </div>
          )}
          {cell.fp_warning && (
            <div className="modal-advice-box">
              ⚠️ Fuel rail pressure differential dropped below 53 PSI in this cell. Verify fuel
              pump voltage and boost-reference hose before adding VE.
            </div>
          )}
        </div>
        <div className="cell-modal-footer">
          <button
            type="button"
            className="header-btn cta-btn"
            onClick={() => {
              onAskGemini(askPrompt);
              onClose();
            }}
          >
            ✨ Ask Gemini About This Cell
          </button>
          <button type="button" className="header-btn secondary-btn" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
