import { useState } from "react";
import { api } from "../services/api";
import type { CopilotStatusResponse, HardwareAdapterInfo, HardwareStatusResponse } from "../types/api";

export type AppViewMode = "tuning" | "live-dash" | "startup-tune";

interface HeaderProps {
  mode: AppViewMode;
  onModeChange: (mode: AppViewMode) => void;
  wsConnected: boolean;
  copilotStatus: CopilotStatusResponse | null;
  audioMuted: boolean;
  onToggleAudioMute: () => void;
  onOpenProfile: () => void;
  onCopyDiagnostics: () => Promise<void>;
  onSaveApiKey: (key: string) => Promise<boolean>;
}

export function Header({
  mode,
  onModeChange,
  wsConnected,
  copilotStatus,
  audioMuted,
  onToggleAudioMute,
  onOpenProfile,
  onCopyDiagnostics,
  onSaveApiKey,
}: HeaderProps) {
  const [keyOpen, setKeyOpen] = useState(false);
  const [hwOpen, setHwOpen] = useState(false);
  const [hwStatus, setHwStatus] = useState<HardwareStatusResponse | null>(null);
  const [hwAdapters, setHwAdapters] = useState<HardwareAdapterInfo[]>([]);
  const [hwMsg, setHwMsg] = useState("");
  const [hwBusy, setHwBusy] = useState(false);

  const [keyInput, setKeyInput] = useState("");
  const [keyMsg, setKeyMsg] = useState("");
  const [diagCopied, setDiagCopied] = useState(false);

  const refreshHardware = async () => {
    const [st, ad] = await Promise.all([
      api.getHardwareStatus().catch(() => null),
      api.getHardwareAdapters().catch(() => null),
    ]);
    if (st) setHwStatus(st);
    if (ad) setHwAdapters(ad.adapters);
  };

  const toggleHardwareDrawer = async () => {
    const next = !hwOpen;
    setHwOpen(next);
    if (next) {
      setKeyOpen(false);
      setHwMsg("");
      await refreshHardware();
    }
  };

  const handleReconnect = async (iface?: string, channel?: string) => {
    setHwBusy(true);
    setHwMsg("Connecting...");
    try {
      const res = await api.reconnectHardware(iface, channel);
      setHwMsg(res.message || (res.status === "success" ? "Connected." : "Connection failed."));
      await refreshHardware();
    } catch (err) {
      setHwMsg(String(err));
    } finally {
      setHwBusy(false);
    }
  };

  const handleSaveKey = async () => {
    const trimmed = keyInput.trim();
    if (!trimmed) {
      setKeyMsg("Enter a valid Gemini API key.");
      return;
    }
    const ok = await onSaveApiKey(trimmed);
    setKeyInput("");
    setKeyMsg(
      ok
        ? "Gemini API key saved securely on server (DPAPI)."
        : "Key saved, but Gemini client is offline."
    );
  };

  const handleCopyDiag = async () => {
    await onCopyDiagnostics();
    setDiagCopied(true);
    window.setTimeout(() => setDiagCopied(false), 2000);
  };

  const geminiActive = Boolean(copilotStatus?.gemini_active);

  return (
    <>
      <header className="app-header">
        <div className="header-left">
          <div className="app-logo">
            <span className="logo-icon">⚡</span>
            <div className="logo-text-group">
              <h1 className="logo-title">HOLLEY EFI COPILOT</h1>
              <span className="logo-subtitle">
                {copilotStatus?.vehicle || "Holley Terminator X / X MAX • Calibration & Diagnostics Studio"}
              </span>
            </div>
          </div>
        </div>

        <div className="header-center">
          <nav className="view-mode-tabs" role="tablist">
            <button
              type="button"
              className={`view-tab-btn ${mode === "live-dash" ? "active" : ""}`}
              role="tab"
              aria-selected={mode === "live-dash"}
              onClick={() => onModeChange("live-dash")}
              title="Full-screen live gauges, pre-pass checklist & circuit health"
            >
              <span>⚡</span> <span>Live Dash</span>
            </button>
            <button
              type="button"
              className={`view-tab-btn ${mode === "tuning" ? "active" : ""}`}
              role="tab"
              aria-selected={mode === "tuning"}
              onClick={() => onModeChange("tuning")}
              title="AI Calibration Copilot & 16×16 VE / Spark Table Studio"
            >
              <span>🎯</span> <span>Tuning Studio</span>
            </button>
            <button
              type="button"
              className={`view-tab-btn ${mode === "startup-tune" ? "active" : ""}`}
              role="tab"
              aria-selected={mode === "startup-tune"}
              onClick={() => onModeChange("startup-tune")}
              title="Generate a safe first-fire startup base tune from your engine & drivetrain specs"
            >
              <span>🛠️</span> <span>Startup Tune</span>
            </button>
          </nav>
        </div>

        <div className="header-right">
          <button
            type="button"
            className="status-pill watcher clickable-pill"
            onClick={toggleHardwareDrawer}
            title="Inspect USB-CAN status, switch to Simulator Demo, or reconnect Holley cable"
          >
            <span className={`status-dot ${wsConnected ? "green" : ""}`} />
            <span>{wsConnected ? "🔌 CAN / Auto-Watch" : "Reconnecting..."}</span>
          </button>

          <button
            type="button"
            className={`status-pill clickable-pill ${geminiActive ? "online" : "offline"}`}
            onClick={() => {
              setKeyOpen((v) => !v);
              setHwOpen(false);
            }}
            title="Configure Gemini 4 API Key"
          >
            <span className={`status-dot ${geminiActive ? "green" : ""}`} />
            <span>{geminiActive ? `AI: ${copilotStatus?.model || "Gemini 4"}` : "🔑 Set AI Key"}</span>
          </button>

          <button
            type="button"
            className="header-btn secondary-btn compact-header-btn"
            onClick={onOpenProfile}
            title="Edit Vehicle Profile, Base Fuel Pressure & Safety Limits"
          >
            <span>🏎️ Profile</span>
          </button>

          <button
            type="button"
            className="header-btn secondary-btn compact-header-btn"
            onClick={handleCopyDiag}
            title="Copy USB-CAN Connection & Diagnostic Log to Clipboard"
          >
            <span>{diagCopied ? "✅ Copied" : "🩺 Log"}</span>
          </button>

          <button
            type="button"
            className="header-btn icon-btn"
            onClick={onToggleAudioMute}
            title={audioMuted ? "Unmute Alert Chimes & Voice" : "Mute Alert Chimes & Voice"}
          >
            <span>{audioMuted ? "🔇" : "🔊"}</span>
          </button>
        </div>
      </header>

      {hwOpen && (
        <div className="key-panel">
          <div className="key-panel-inner hw-drawer-inner">
            <div className="key-panel-info">
              <strong>🔌 CAN Hardware &amp; Connection Manager</strong>
              <p>
                Active:{" "}
                <code>
                  {hwStatus ? `${hwStatus.interface}:${hwStatus.channel}` : "Loading..."}
                </code>{" "}
                • Streaming:{" "}
                <strong>{hwStatus?.is_running ? "YES (Live CAN)" : "Standby / Auto-Watch"}</strong>
                {hwStatus?.winusb_lock?.locked && (
                  <span style={{ color: "#f59e0b" }}>
                    {" "}
                    • Terminator X.exe holds WinUSB cable (watching Data Logs folder)
                  </span>
                )}
              </p>
            </div>
            <div className="key-panel-form" style={{ flexWrap: "wrap" }}>
              <button
                type="button"
                className="header-btn cta-btn"
                disabled={hwBusy}
                onClick={() => handleReconnect("holley", "HOLLEY_USBCAN_0")}
              >
                🔌 Connect Holley Cable
              </button>
              <button
                type="button"
                className="header-btn secondary-btn"
                disabled={hwBusy}
                onClick={() => handleReconnect("simulator", "multi_cycle")}
              >
                🧪 Start Simulator Demo
              </button>
              <button
                type="button"
                className="header-btn secondary-btn"
                disabled={hwBusy}
                onClick={refreshHardware}
              >
                🔄 Scan Adapters
              </button>
              <button
                type="button"
                className="header-btn secondary-btn"
                onClick={() => setHwOpen(false)}
              >
                Close
              </button>
            </div>
            {hwAdapters.length > 0 && (
              <div className="hw-adapters-row">
                {hwAdapters.map((ad, idx) => (
                  <button
                    key={`${ad.adapter_type}_${idx}`}
                    type="button"
                    className="hw-adapter-chip"
                    disabled={hwBusy}
                    onClick={() => handleReconnect(ad.adapter_type, ad.channel)}
                    title={ad.description || ad.name}
                  >
                    {ad.recommended ? "⭐ " : ""}
                    {ad.name} ({ad.adapter_type})
                  </button>
                ))}
              </div>
            )}
            {hwMsg && <div className="key-save-status">{hwMsg}</div>}
          </div>
        </div>
      )}

      {keyOpen && (
        <div className="key-panel">
          <div className="key-panel-inner">
            <div className="key-panel-info">
              <strong>Google Gemini 4 API Key</strong>
              <p>
                Encrypted server-side with Windows DPAPI (never stored in browser localStorage).
                Enables multi-turn reasoning and grounded tool calling with Gemini 4.
              </p>
            </div>
            <div className="key-panel-form">
              <input
                type="password"
                value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)}
                placeholder="AIzaSy..."
                autoComplete="off"
              />
              <button type="button" className="header-btn cta-btn" onClick={handleSaveKey}>
                Save Key
              </button>
              <button
                type="button"
                className="header-btn secondary-btn"
                onClick={() => setKeyOpen(false)}
              >
                Close
              </button>
            </div>
            {keyMsg && <div className="key-save-status">{keyMsg}</div>}
          </div>
        </div>
      )}
    </>
  );
}
