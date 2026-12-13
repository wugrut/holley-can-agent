import { useState } from "react";
import type { CopilotStatusResponse } from "../types/api";

interface HeaderProps {
  mode: "tuning" | "live-dash";
  onModeChange: (mode: "tuning" | "live-dash") => void;
  wsConnected: boolean;
  copilotStatus: CopilotStatusResponse | null;
  audioMuted: boolean;
  onToggleAudioMute: () => void;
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
  onCopyDiagnostics,
  onSaveApiKey,
}: HeaderProps) {
  const [keyOpen, setKeyOpen] = useState(false);
  const [keyInput, setKeyInput] = useState("");
  const [keyMsg, setKeyMsg] = useState("");
  const [diagCopied, setDiagCopied] = useState(false);

  const handleSaveKey = async () => {
    const trimmed = keyInput.trim();
    if (!trimmed) {
      setKeyMsg("Enter a valid Gemini API key.");
      return;
    }
    const ok = await onSaveApiKey(trimmed);
    setKeyInput("");
    setKeyMsg(ok ? "Gemini API key saved securely on server (DPAPI)." : "Key saved, but Gemini client is offline.");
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
              title="Full-screen live gauges, presets & circuit health"
            >
              <span>⚡</span> <span>Live Dash</span>
            </button>
            <button
              type="button"
              className={`view-tab-btn ${mode === "tuning" ? "active" : ""}`}
              role="tab"
              aria-selected={mode === "tuning"}
              onClick={() => onModeChange("tuning")}
              title="AI Calibration Copilot & 16×16 VE Table Optimizer"
            >
              <span>🎯</span> <span>Tuning Studio</span>
            </button>
          </nav>
        </div>

        <div className="header-right">
          <div
            className="status-pill watcher"
            title="WebSocket & Auto-watch status for Documents\\Holley\\Data Logs"
          >
            <span className={`status-dot ${wsConnected ? "green" : ""}`} />
            <span>{wsConnected ? "Auto-Watch Active" : "Reconnecting..."}</span>
          </div>
          <div
            className={`status-pill ${geminiActive ? "online" : "offline"}`}
            title="Gemini AI Status"
          >
            <span className={`status-dot ${geminiActive ? "green" : ""}`} />
            <span>{geminiActive ? `AI: ${copilotStatus?.model || "Gemini"}` : "OFFLINE EXPERT"}</span>
          </div>
          <button
            type="button"
            className="header-btn icon-btn"
            onClick={onToggleAudioMute}
            title={audioMuted ? "Unmute Alert Chimes & Voice" : "Mute Alert Chimes & Voice"}
          >
            <span>{audioMuted ? "🔇" : "🔊"}</span>
          </button>
          <button
            type="button"
            className="header-btn icon-btn"
            onClick={handleCopyDiag}
            title="Copy USB-CAN Connection & Diagnostic Log to Clipboard"
          >
            <span>{diagCopied ? "✅" : "🩺"}</span>
          </button>
          <button
            type="button"
            className="header-btn icon-btn"
            onClick={() => setKeyOpen((v) => !v)}
            title="Configure Gemini API Key"
          >
            <span>🔑</span>
          </button>
        </div>
      </header>

      {keyOpen && (
        <div className="key-panel">
          <div className="key-panel-inner">
            <div className="key-panel-info">
              <strong>Google Gemini API Key</strong>
              <p>
                Encrypted server-side with Windows DPAPI (never stored in browser localStorage).
                Enables multi-turn reasoning and agentic tool calling with Gemini 4.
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
