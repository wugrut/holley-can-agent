import { useCallback, useEffect, useMemo, useState } from "react";
import { CopilotPanel } from "./components/CopilotPanel";
import { DatalogBrowserModal } from "./components/DatalogBrowserModal";
import { Header, type AppViewMode } from "./components/Header";
import { LiveAlertToasts } from "./components/LiveAlertToasts";
import { LiveDash } from "./components/LiveDash";
import { ReplayBar } from "./components/ReplayBar";
import { SafetyBanner } from "./components/SafetyBanner";
import { StartupTunePanel } from "./components/StartupTunePanel";
import { TunePickerModal } from "./components/TunePickerModal";
import { VehicleProfileModal } from "./components/VehicleProfileModal";
import { VeOptimizerPanel } from "./components/VeOptimizerPanel";
import { useTelemetrySocket } from "./hooks/useTelemetrySocket";
import { api } from "./services/api";
import { isAudioMuted, playAlertChime, setAudioMuted, speakAnnouncement } from "./utils/audio";
import type {
  ChannelCatalogEntry,
  ChatMessage,
  CopilotStatusResponse,
  LiveAlert,
  LiveChannel,
  ReplayDataPayload,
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

const PROMPT_STARTUP_KEY = "holley_prompt_tune_on_startup";
const RECENT_TUNES_KEY = "holley_recent_terx_paths";

function readPromptOnStartup(): boolean {
  try {
    return localStorage.getItem(PROMPT_STARTUP_KEY) !== "false";
  } catch {
    return true;
  }
}

function readRecentTunes(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_TUNES_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function nowLabel(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function App() {
  const [mode, setMode] = useState<AppViewMode>("tuning");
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
  const [tunePickerOpen, setTunePickerOpen] = useState(false);
  const [tunePickerIsStartup, setTunePickerIsStartup] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [logBrowserOpen, setLogBrowserOpen] = useState(false);
  const [replayData, setReplayData] = useState<ReplayDataPayload | null>(null);
  const [replayIdx, setReplayIdx] = useState(0);
  const [promptOnStartup, setPromptOnStartup] = useState<boolean>(() => readPromptOnStartup());
  const [recentTunePaths, setRecentTunePaths] = useState<string[]>(() => readRecentTunes());

  const recordRecentTune = useCallback((path: string | null | undefined) => {
    if (!path) return;
    setRecentTunePaths((prev) => {
      const key = path.trim().toLowerCase().replace(/\//g, "\\");
      const next = [path, ...prev.filter((p) => p.trim().toLowerCase().replace(/\//g, "\\") !== key)].slice(0, 6);
      try {
        localStorage.setItem(RECENT_TUNES_KEY, JSON.stringify(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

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

  const effectiveChannels = useMemo<Record<string, LiveChannel>>(() => {
    if (!replayData || replayData.frames.length === 0) return channels;
    const frame = replayData.frames[Math.min(replayIdx, replayData.frames.length - 1)];
    if (!frame) return channels;
    const out: Record<string, LiveChannel> = {};
    for (const [name, val] of Object.entries(frame.channels)) {
      out[name] = {
        name,
        label: name.toUpperCase(),
        unit: "",
        value: val,
        timestamp: frame.t,
      };
    }
    return out;
  }, [replayData, replayIdx, channels]);

  const liveRpm = channels.rpm?.value ?? 0;
  const isEngineRunning = !replayData && liveRpm > 400;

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
      const [catRes, statusRes, terxRes, autoRes, matRes] = await Promise.all([
        api.getChannelsCatalog().catch(() => null),
        api.getCopilotStatus().catch(() => null),
        api.discoverTerx().catch(() => null),
        api.getAutosaveStatus().catch(() => null),
        api.getOptimizerMatrix(true, false).catch(() => null),
      ]);
      if (catRes) setCatalog(catRes.channels);
      if (statusRes) setCopilotStatus(statusRes);
      if (terxRes) setTerxList(terxRes.calibrations);
      if (autoRes?.available && (autoRes.total_samples ?? 0) > 0) setAutosaveInfo(autoRes);
      if (matRes) {
        setMatrix(matRes);
        if (matRes.tune_history) setRevisions(matRes.tune_history);
        if (matRes.last_auto_ingested_log) setActiveLogName(matRes.last_auto_ingested_log);
      }
      if (!matRes?.loaded_terx_path && readPromptOnStartup()) {
        setTunePickerIsStartup(true);
        setTunePickerOpen(true);
      }
    };
    init();
  }, []);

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

  const announceLoadedTune = useCallback(
    (name: string, loadedMatrix?: VeMatrixPayload) => {
      const rpms = loadedMatrix?.rpm_axis || [];
      const maps = loadedMatrix?.map_axis_desc || [];
      const axisSummary =
        rpms.length && maps.length
          ? ` (${Math.min(...maps)}–${Math.max(...maps)} kPa × ${Math.min(...rpms)}–${Math.max(...rpms)} RPM${loadedMatrix?.has_spark_table ? ", Base Spark table loaded" : ""})`
          : "";
      appendMessage(
        "assistant",
        "CALIBRATION LOADED",
        `Loaded **${name}** as the active base tune${axisSummary}. Ready for live CAN tracing, datalog ingestion, or Gemini cell analysis.`
      );
    },
    [appendMessage]
  );

  const handleLoadTerxPath = useCallback(
    async (path: string) => {
      const res = await api.loadTerx(path);
      if (res.status !== "success") {
        throw new Error(res.message || "Failed to load .terx calibration.");
      }
      if (res.matrix) {
        setMatrix(res.matrix);
        if (res.matrix.tune_history) setRevisions(res.matrix.tune_history);
      }
      const loadedPath = res.matrix?.loaded_terx_path || path;
      recordRecentTune(loadedPath);
      const fname = loadedPath.split(/[\\/]/).pop() || loadedPath;
      announceLoadedTune(fname, res.matrix);
      const disc = await api.discoverTerx().catch(() => null);
      if (disc) setTerxList(disc.calibrations);
    },
    [announceLoadedTune, recordRecentTune]
  );

  const handleUploadTerxFile = useCallback(
    async (file: File) => {
      const res = await api.uploadTerx(file);
      if (res.status !== "success") {
        throw new Error(res.message || "Failed to parse uploaded .terx file.");
      }
      if (res.matrix) {
        setMatrix(res.matrix);
        if (res.matrix.tune_history) setRevisions(res.matrix.tune_history);
      }
      const loadedPath = res.matrix?.loaded_terx_path || res.path;
      recordRecentTune(loadedPath);
      announceLoadedTune(res.filename || file.name, res.matrix);
      const disc = await api.discoverTerx().catch(() => null);
      if (disc) setTerxList(disc.calibrations);
    },
    [announceLoadedTune, recordRecentTune]
  );

  const handleRefreshTerxList = useCallback(async () => {
    const disc = await api.discoverTerx().catch(() => null);
    if (disc) setTerxList(disc.calibrations);
  }, []);

  const handleOpenTunePicker = useCallback(() => {
    setTunePickerIsStartup(false);
    setTunePickerOpen(true);
    handleRefreshTerxList();
  }, [handleRefreshTerxList]);

  const handleIngestDatalogPath = useCallback(
    async (path: string, name: string) => {
      const res = await api.ingestDatalogByPath(path);
      if (res.status !== "success") {
        throw new Error(res.message || "Failed to load datalog.");
      }
      setActiveLogName(name);
      if (res.matrix) {
        setMatrix(res.matrix);
        if (res.matrix.tune_history) setRevisions(res.matrix.tune_history);
      }
      appendMessage("assistant", "DATALOG INGESTED", `Loaded **${name}** into the 16×16 VE Optimizer.`);
    },
    [appendMessage]
  );

  const handleStartReplay = useCallback(
    async (path: string, name: string) => {
      const res = await api.getReplayFrames(path, 500);
      if (res.status !== "success" || !res.frames?.length) {
        throw new Error(res.message || "No replayable telemetry frames found in this datalog.");
      }
      setReplayData(res);
      setReplayIdx(0);
      setActiveLogName(`Replay: ${name}`);
    },
    []
  );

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
        onOpenProfile={() => setProfileOpen(true)}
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

      {replayData && (
        <ReplayBar
          replay={replayData}
          frameIndex={replayIdx}
          onFrameIndexChange={setReplayIdx}
          onExit={() => setReplayData(null)}
        />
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
            profileLabel={
              matrix?.platform
                ? `${matrix.platform}${matrix.base_fuel_psi ? ` • ${matrix.base_fuel_psi} PSI` : ""}`
                : copilotStatus?.vehicle
            }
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
            onOpenDatalogBrowser={() => setLogBrowserOpen(true)}
          />
          <VeOptimizerPanel
            matrix={matrix}
            channels={effectiveChannels}
            includeLearn={includeLearn}
            boostExtrapolate={boostExtrapolate}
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
            onOpenTunePicker={handleOpenTunePicker}
            onSmoothCells={async (cells) => {
              const res = await api.smoothVeCells(cells, 0.5, includeLearn, boostExtrapolate);
              if (res.matrix) {
                setMatrix(res.matrix);
                if (res.matrix.tune_history) setRevisions(res.matrix.tune_history);
              }
            }}
            onNudgeCells={async (cells, pctDelta) => {
              const res = await api.nudgeVeCells(cells, pctDelta, includeLearn, boostExtrapolate);
              if (res.matrix) {
                setMatrix(res.matrix);
                if (res.matrix.tune_history) setRevisions(res.matrix.tune_history);
              }
            }}
            onExportTerx={async (applyKnockSparkPull) => {
              const res = await api.exportTerx(
                includeLearn,
                matrix?.loaded_terx_path,
                boostExtrapolate,
                applyKnockSparkPull
              );
              appendMessage(
                "assistant",
                "TERX EXPORT",
                res.status === "success"
                  ? `${res.message || `Saved calibrated tune to ${res.output_path || res.output_filename || res.filename}`}`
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
      ) : mode === "startup-tune" ? (
        <StartupTunePanel
          activeTerxPath={matrix?.loaded_terx_path ?? null}
          onAppliedToStudio={async (nextMatrix, label) => {
            setMatrix(nextMatrix);
            if (nextMatrix.tune_history) setRevisions(nextMatrix.tune_history);
            const status = await api.getCopilotStatus().catch(() => null);
            if (status) setCopilotStatus(status);
            appendMessage(
              "assistant",
              "STARTUP TUNE LOADED",
              `Loaded safe-start baseline **${label}** (16×16 Base Fuel VE & Base Spark Timing) into Tuning Studio and synced vehicle limits. Connect your Holley USB-CAN cable or log a gentle warmup run to start trimming cells.`
            );
            setMode("tuning");
          }}
          onAskGemini={(prompt) => {
            setMode("tuning");
            handleAsk(prompt);
          }}
          onOpenTunePicker={handleOpenTunePicker}
        />
      ) : (
        <LiveDash channels={effectiveChannels} historyRef={historyRef} catalog={catalog} fps={replayData ? 20 : fps} />
      )}

      <TunePickerModal
        open={tunePickerOpen}
        isStartupPrompt={tunePickerIsStartup}
        terxList={terxList}
        activeTunePath={matrix?.loaded_terx_path ?? null}
        recentPaths={recentTunePaths}
        promptOnStartup={promptOnStartup}
        onTogglePromptOnStartup={(enabled) => {
          setPromptOnStartup(enabled);
          try {
            localStorage.setItem(PROMPT_STARTUP_KEY, enabled ? "true" : "false");
          } catch {
            // ignore storage errors
          }
        }}
        onSelectPath={handleLoadTerxPath}
        onUploadFile={handleUploadTerxFile}
        onRefreshList={handleRefreshTerxList}
        onOpenStartupBuilder={() => setMode("startup-tune")}
        onClose={() => setTunePickerOpen(false)}
      />

      <VehicleProfileModal
        open={profileOpen}
        onClose={() => setProfileOpen(false)}
        onSaved={async (profile, nextMatrix, msg) => {
          if (nextMatrix) setMatrix(nextMatrix);
          const status = await api.getCopilotStatus().catch(() => null);
          if (status) setCopilotStatus(status);
          appendMessage(
            "assistant",
            "VEHICLE PROFILE UPDATED",
            msg || `Active vehicle profile updated to **${profile.vehicle}** (${profile.limits.base_fuel_psi} PSI base rail).`
          );
        }}
      />

      <DatalogBrowserModal
        open={logBrowserOpen}
        onClose={() => setLogBrowserOpen(false)}
        onLoadDatalog={handleIngestDatalogPath}
        onReplayDatalog={handleStartReplay}
      />

      <LiveAlertToasts
        alerts={liveAlerts}
        onDismiss={(id) => setLiveAlerts((prev) => prev.filter((a) => a.id !== id))}
        onClearAll={() => setLiveAlerts([])}
      />
    </>
  );
}
