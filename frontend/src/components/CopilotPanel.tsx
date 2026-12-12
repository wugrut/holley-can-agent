import { useRef, useState, type DragEvent, type FormEvent } from "react";
import type { ChatMessage } from "../types/api";

interface CopilotPanelProps {
  messages: ChatMessage[];
  model: string;
  activeLogName: string | null;
  asking: boolean;
  onModelChange: (model: string) => void;
  onClearChat: () => void;
  onAsk: (question: string) => void;
  onUploadDatalog: (file: File) => void;
}

const QUICK_PROMPTS = [
  { icon: "⛽", label: "Fuel Pressure Tracking", query: "Audit my fuel pressure: is rail differential tracking 1:1 with manifold pressure?" },
  { icon: "📈", label: "WOT Pull & AFR Safety", query: "Analyze my last WOT datalog pull and check AFR safety margin" },
  { icon: "🎯", label: "16×16 VE Trim Map", query: "Generate a 16x16 VE table correction with learn trims folded in" },
  { icon: "🔍", label: "Idle Stability & IAC", query: "Audit idle stability, IAC position, and vacuum/fueling consistency" },
  { icon: "🏎️", label: "Launch / 2-Step Staging", query: "Check launch / transbrake staging RPM, timing retard, and boost stability" },
  { icon: "⚙️", label: "Drivetrain & Converter Slip", query: "Audit transmission shifts and torque converter slip under WOT load" },
];

export function CopilotPanel({
  messages,
  model,
  activeLogName,
  asking,
  onModelChange,
  onClearChat,
  onAsk,
  onUploadDatalog,
}: CopilotPanelProps) {
  const [input, setInput] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || asking) return;
    setInput("");
    onAsk(q);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) onUploadDatalog(file);
  };

  return (
    <section className="panel copilot-panel">
      <div className="panel-header">
        <div className="panel-title-group">
          <span className="panel-icon">🤖</span>
          <h2>AI CALIBRATION COPILOT</h2>
        </div>
        <div className="panel-controls">
          <button
            type="button"
            className="header-btn secondary-btn"
            onClick={() => fileInputRef.current?.click()}
            title="Upload a .dl or .dlz datalog from disk"
          >
            <span>📂</span> <span>Load Datalog</span>
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".dl,.dlz,.csv"
            style={{ display: "none" }}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadDatalog(f);
              e.target.value = "";
            }}
          />
          <select
            className="header-btn secondary-btn"
            value={model}
            onChange={(e) => onModelChange(e.target.value)}
            title="Gemini model (Hydrogen = fast agentic default, Neon = deep diagnostics, Carbon = max reasoning, 3.8 Flash = ultra-fast)"
          >
            <option value="gemini-4-hydrogen">4 Hydrogen (Default)</option>
            <option value="gemini-4-neon">4 Neon (Deep)</option>
            <option value="gemini-4-carbon">4 Carbon (Max)</option>
            <option value="gemini-3.8-flash">3.8 Flash (Fast)</option>
          </select>
          <button
            type="button"
            className="header-btn secondary-btn"
            onClick={onClearChat}
            title="Clear conversation memory"
          >
            <span>🧹</span> <span>Clear Chat</span>
          </button>
          <span className="badge">{model}</span>
        </div>
      </div>

      <div
        className={`dropzone-banner ${dragOver ? "drag-over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
      >
        <div className="dropzone-content">
          <span className="drop-icon">📥</span>
          <div className="drop-info">
            <strong>{activeLogName || "Drop .dl or .dlz Datalog Here"}</strong>
            <span>or auto-ingest will pull from Documents\Holley\Data Logs</span>
          </div>
        </div>
      </div>

      <div className="prompt-chips-wrapper">
        <div className="chips-label">QUICK TUNER PROMPTS</div>
        <div className="prompt-chips">
          {QUICK_PROMPTS.map((chip) => (
            <button
              key={chip.label}
              type="button"
              className="prompt-chip"
              disabled={asking}
              onClick={() => onAsk(chip.query)}
            >
              <span>{chip.icon}</span> {chip.label}
            </button>
          ))}
        </div>
      </div>

      <div className="chat-feed">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-msg ${msg.role}`}>
            <div className="msg-header">
              <span className="msg-icon">{msg.role === "assistant" ? "✨" : "👤"}</span>
              <strong className="msg-author">{msg.author}</strong>
              <span className="msg-time">{msg.time}</span>
            </div>
            <div className="msg-body" style={{ whiteSpace: "pre-wrap" }}>
              {msg.content}
            </div>
          </div>
        ))}
        {asking && (
          <div className="chat-msg assistant">
            <div className="msg-header">
              <span className="msg-icon">⏳</span>
              <strong className="msg-author">ANALYZING TELEMETRY...</strong>
            </div>
          </div>
        )}
      </div>

      <form className="chat-form" onSubmit={handleSubmit}>
        <div className="input-container">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask Gemini about your tune, datalog, or engine behavior..."
            autoComplete="off"
          />
          <button type="submit" className="send-btn" disabled={asking}>
            <span>Ask</span>
            <span className="send-arrow">➤</span>
          </button>
        </div>
        <div className="chat-form-footer">
          <span className="footer-safety">🛡️ Passive Calibration Decision-Support</span>
          <span>Grounded in Active Vehicle Profile (config.yaml)</span>
        </div>
      </form>
    </section>
  );
}
