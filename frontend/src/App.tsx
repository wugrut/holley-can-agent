import { useCallback, useEffect, useState } from "react";
import { CopilotPanel } from "./components/CopilotPanel";
import { Header } from "./components/Header";
import { LiveAlertToasts } from "./components/LiveAlertToasts";
import { LiveDash } from "./components/LiveDash";
import { SafetyBanner } from "./components/SafetyBanner";
import { VeOptimizerPanel } from "./components/VeOptimizerPanel";
import { useTelemetrySocket } from "./hooks/useTelemetrySocket";
import { api } from "./services/api";
import { isAudioMuted, playAlertChime, setAudioMuted, speakAnnouncement } from "./utils/audio";
import type {
  ChannelCatalogEntry,
  ChatMessage,
  CopilotStatusResponse,
  LiveAlert,
  TerxCalibrationSummary,
  TuneRevision,
  VeMatrixPayload,
} from "./types/api";

const WELCOME_MSG: ChatMessage = {
  id: "welcome",
  role: "assistant",
  author: "GEMINI EFI INTELLIGENCE COPILOT",
  time: "Ready",
  content:
    "Welcome! I'm your AI Calibration Co-Driver for Holley Terminator X / X MAX EFI systems.\n\nConnect your Holley USB-CAN cable, click any quick prompt above, select a cell or region on the 16×16 table, or drop a .dl/.dlz datalog to begin.",
};

function nowLabel(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function App() {
  const [mode, setMode] = useState<"tuning" | "live-dash">("tuning");
  const [catalog, setCatalog] = useState<ChannelCatalogEntry[]>([]);
  const [copilotStatus, setCopilotStatus] = useState<CopilotStatusResponse | null>(null);
  const [matrix, setMatrix] = useState<VeMatrixPayload | null>(null);
  const [includeLearn, setIncludeLearn] = useState(true);
  const [boostExtrapolate, setBoostExtrapolate] = useState(false);
  const [terxList, setTerxList] = useState<TerxCalibrationSummary[]>([]);
  const [revisions, setRevisions] = useState<TuneRevision[]>([]);
  const [activeLogName, setActiveLogName] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MSG]);
  const [asking, setAsking] = useState(false);
  const [audioMuted, setAudioMutedState] = useState<boolean>(() => isAudioMuted());
  const [liveAlerts, setLiveAlerts] = useState<LiveAlert[]>([]);
  const [autosaveInfo, setAutosaveInfo] = useState<{ available: boolean; last_source?: string; total_samples?: number } | null>(null);

  const appendMessage = useCallback((role: "user" | "assistant", author: string, content: string) => {
    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}_${Math.random()}`, role, author, time: nowLabel(), content },
    ]);
  }, []);

  const refreshMatrix = useCallback(async (foldLearn: boolean, extrapolateBoost: boolean) => {
    const data = await api.getOptimizerMatrix(foldLearn, extrapolateBoost);
    setMatrix(data);
    if (data.tune_history) setRevisions(data.tune_history);
    if (data.last_auto_ingested_log) setActiveLogName(data.last_auto_ingested_log);
  }, []);

  const { channels, connected, fps, historyRef } = useTelemetrySocket({
    onAutoPull: (evt) => {
      setActiveLogName(evt.log_name);
      if (evt.matrix) setMatrix(evt.matrix);
      playAlertChime(evt.safety_level === "critical" ? "critical" : "warning");
      if (evt.gemini_answer) {
        appendMessage("assistant", `AUTO-PILOT AUDIT (${evt.log_name})`, evt.gemini_answer);
        speakAnnouncement(evt.gemini_answer);
      }
    },
    onAutoTune: (evt) => {
      playAlertChime("info");
      if (evt.gemini_answer) {
        appendMessage("assistant", `TUNE AUDIT (${evt.tune_name})`, evt.gemini_answer);
      }
    },
    onLiveAlerts: (incoming) => {
      const worst = incoming.some((a) => a.severity === "critical")
        ? "critical"
        : incoming.some((a) => a.severity === "warning")
        ? "warning"
        : "info";
      playAlertChime(worst);
      setLiveAlerts((prev) => [...incoming, ...prev].slice(0, 8));
    },
  });

  const liveRpm = channels.rpm?.value ?? 0;
  const isEngineRunning = liveRpm > 400;

  useEffect(() => {
    if (!isEngineRunning) return;
    const timer = window.setInterval(() => {
      refreshMatrix(includeLearn, boostExtrapolate).catch(() => {});
    }, 1500);
    return () => window.clearInterval(timer);
  }, [isEngineRunning, includeLearn, boostExtrapolate, refreshMatrix]);

  useEffect(() => {
    // Migrate any legacy browser-stored key once to DPAPI server storage and remove from localStorage
    const legacyKey = localStorage.getItem("holley_gemini_api_key");
    const init = async () => {
      if (legacyKey) {
        await api.setCopilotKey(legacyKey).catch(() => {});
        localStorage.removeItem("holley_gemini_api_key");
      }
      const [catRes, statusRes, terxRes, autoRes] = await Promise.all([
        api.getChannelsCatalog().catch(() => null),
        api.getCopilotStatus().catch(() => null),
        api.discoverTerx().catch(() => null),
        api.getAutosaveStatus().catch(() => null),
      ]);
      if (catRes) setCatalog(catRes.channels);
      if (statusRes) setCopilotStatus(statusRes);
      if (terxRes) setTerxList(terxRes.calibrations);
      if (autoRes?.available && (autoRes.total_samples ?? 0) > 0) setAutosaveInfo(autoRes);
      await refreshMatrix(true, false).catch(() => {});
    };
    init();
  }, [refreshMatrix]);

  const handleAsk = async (question: string) => {
    appendMessage("user", "TUNER", question);
    setAsking(true);
    try {
      const res = await api.askCopilot(question);
      const authorLabel = res.fallback_reason
        ? `OFFLINE FALLBACK (${res.fallback_reason.slice(0, 48)})`
        : res.model
        ? `GEMINI (${res.model})`
        : "EFI COPILOT";
      appendMessage(
        "assistant",
        authorLabel,
        res.answer || res.error || "No response received."
      );
    } catch (err) {
      appendMessage("assistant", "ERROR", String(err));
    } finally {
      setAsking(false);
    }
  };

  const handleUploadDatalog = async (file: File) => {
    setActiveLogName(`Uploading ${file.name}...`);
    try {
      const res = await api.uploadDatalog(file);
      if (res.status === "success") {
        setActiveLogName(res.filename || file.name);
        if (res.matrix) setMatrix(res.matrix);
        const hist = await api.getOptimizerHistory().catch(() => null);
        if (hist?.history) setRevisions(hist.history);
        appendMessage("assistant", "DATALOG INGESTED", `Loaded ${res.filename || file.name} into 16×16 VE Optimizer.`);
      } else {
        setActiveLogName(null);
        appendMessage("assistant", "UPLOAD ERROR", res.message || "Failed to parse datalog.");
      }
    } catch (err) {
      setActiveLogName(null);
      appendMessage("assistant", "UPLOAD ERROR", String(err));
    }
  };

  return (
    <>
      <Header
        mode={mode}
        onModeChange={setMode}
        wsConnected={connected}
        copilotStatus={copilotStatus}
        audioMuted={audioMuted}
        onToggleAudioMute={() => {
          const next = !audioMuted;
          setAudioMutedState(next);
          setAudioMuted(next);
        }}
        onCopyDiagnostics={async () => {
          const res = await api.getDiagnosticsLog();
          await navigator.clipboard.writeText(res.text_report);
        }}
        onSaveApiKey={async (key) => {
          const res = await api.setCopilotKey(key);
          const status = await api.getCopilotStatus().catch(() => null);
          if (status) setCopilotStatus(status);
          return res.gemini_active;
        }}
      />

      {autosaveInfo?.available && (matrix?.total_samples ?? 0) === 0 && (
        <div className="autosave-banner">
          <span>
            💾 Previous tuning session autosave found ({autosaveInfo.total_samples} steady samples from{" "}
            <strong>{autosaveInfo.last_source || "last run"}</strong>).
          </span>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="header-btn cta-btn"
              onClick={async () => {
                const res = await api.restoreAutosave();
                if (res.matrix) setMatrix(res.matrix);
                setAutosaveInfo(null);
              }}
            >
              Restore Session
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={() => setAutosaveInfo(null)}
            >
              Start Fresh
            </button>
          </div>
        </div>
      )}

      <SafetyBanner
        alerts={matrix?.safety_alerts || []}
        level={matrix?.safety_level || "info"}
        source={matrix?.last_source}
      />

      {mode === "tuning" ? (
        <main className="main-workspace">
          <CopilotPanel
            messages={messages}
            model={copilotStatus?.model || "gemini-4-hydrogen"}
            activeLogName={activeLogName}
            asking={asking}
            onModelChange={async (model) => {
              await api.setCopilotModel(model);
              const status = await api.getCopilotStatus().catch(() => null);
              if (status) setCopilotStatus(status);
            }}
            onClearChat={async () => {
              await api.resetCopilotChat();
              setMessages([WELCOME_MSG]);
            }}
            onAsk={handleAsk}
            onUploadDatalog={handleUploadDatalog}
          />
          <VeOptimizerPanel
            matrix={matrix}
            channels={channels}
            includeLearn={includeLearn}
            boostExtrapolate={boostExtrapolate}
            terxList={terxList}
            revisions={revisions}
            onToggleIncludeLearn={async (checked) => {
              setIncludeLearn(checked);
              await refreshMatrix(checked, boostExtrapolate);
            }}
            onToggleBoostExtrapolate={async (checked) => {
              setBoostExtrapolate(checked);
              await refreshMatrix(includeLearn, checked);
            }}
            onResetOptimizer={async () => {
              const res = await api.resetOptimizer();
              if (res.matrix) setMatrix(res.matrix);
            }}
            onLoadTerx={async (path) => {
              const res = await api.loadTerx(path);
              if (res.matrix) setMatrix(res.matrix);
            }}
            onUploadTerx={async (file) => {
              const res = await api.uploadTerx(file);
              if (res.matrix) setMatrix(res.matrix);
              const disc = await api.discoverTerx().catch(() => null);
              if (disc) setTerxList(disc.calibrations);
            }}
            onExportTerx={async () => {
              const res = await api.exportTerx(includeLearn, matrix?.loaded_terx_path, boostExtrapolate);
              appendMessage(
                "assistant",
                "TERX EXPORT",
                res.status === "success"
                  ? `Saved calibrated tune to ${res.output_path || res.filename}`
                  : res.message || "Export failed."
              );
            }}
            onRevertRevision={async (id) => {
              const res = await api.revertOptimizer(id);
              if (res.matrix) setMatrix(res.matrix);
            }}
            onAskGemini={handleAsk}
          />
        </main>
      ) : (
        <LiveDash channels={channels} historyRef={historyRef} catalog={catalog} fps={fps} />
      )}

      <LiveAlertToasts
        alerts={liveAlerts}
        onDismiss={(id) => setLiveAlerts((prev) => prev.filter((a) => a.id !== id))}
        onClearAll={() => setLiveAlerts([])}
      />
    </>
  );
}
