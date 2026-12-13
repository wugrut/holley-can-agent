import type {
  ChannelsCatalogResponse,
  CopilotAskResponse,
  CopilotStatusResponse,
  DiscoveredDatalogEntry,
  HardwareAdaptersResponse,
  HardwareStatusResponse,
  ReplayDataPayload,
  RunLogSession,
  StartupBuildSpec,
  StartupPreset,
  StartupTuneResponse,
  TerxDiscoverResponse,
  TuneRevision,
  VeMatrixPayload,
  VehicleProfileData,
} from "../types/api";

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getChannelsCatalog(): Promise<ChannelsCatalogResponse> {
    return jsonFetch("/api/channels/catalog");
  },

  getCopilotStatus(): Promise<CopilotStatusResponse> {
    return jsonFetch("/api/copilot/status");
  },

  setCopilotKey(apiKey: string) {
    return jsonFetch<{ status: string; gemini_active: boolean; model: string }>("/api/copilot/set_key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: apiKey }),
    });
  },

  setCopilotModel(model: string) {
    return jsonFetch<{ status: string; model: string; gemini_active: boolean }>("/api/copilot/set_model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model }),
    });
  },

  resetCopilotChat() {
    return jsonFetch<{ status: string; cleared_messages: number; history_turns: number }>(
      "/api/copilot/reset_chat",
      { method: "POST" }
    );
  },

  askCopilot(question: string, apiKey?: string, datalogPath?: string): Promise<CopilotAskResponse> {
    return jsonFetch("/api/copilot/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, api_key: apiKey, datalog_path: datalogPath }),
    });
  },

  getDiagnosticsLog() {
    return jsonFetch<{ status: string; log_path: string | null; text_report: string }>(
      "/api/hardware/diagnostics_log"
    );
  },

  getHardwareStatus(): Promise<HardwareStatusResponse> {
    return jsonFetch("/api/hardware/status");
  },

  getHardwareAdapters(): Promise<HardwareAdaptersResponse> {
    return jsonFetch("/api/hardware/adapters");
  },

  reconnectHardware(iface?: string, channel?: string) {
    return jsonFetch<{
      status: string;
      message: string;
      interface?: string;
      channel?: string;
    }>("/api/hardware/reconnect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interface: iface, channel }),
    });
  },

  getOptimizerMatrix(includeLearn = true, boostSafetyExtrapolate = false): Promise<VeMatrixPayload> {
    return jsonFetch(
      `/api/optimizer/matrix?include_learn=${includeLearn ? "true" : "false"}&boost_safety_extrapolate=${boostSafetyExtrapolate ? "true" : "false"}`
    );
  },

  resetOptimizer() {
    return jsonFetch<{ status: string; matrix: VeMatrixPayload }>("/api/optimizer/reset", {
      method: "POST",
    });
  },

  getOptimizerHistory() {
    return jsonFetch<{ status: string; history: TuneRevision[] }>("/api/optimizer/history");
  },

  revertOptimizer(id: string) {
    return jsonFetch<{ status: string; matrix?: VeMatrixPayload; message?: string }>("/api/optimizer/revert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
  },

  getAutosaveStatus() {
    return jsonFetch<{ available: boolean; saved_at?: number; last_source?: string; total_samples?: number }>(
      "/api/optimizer/autosave_status"
    );
  },

  restoreAutosave() {
    return jsonFetch<{ status: string; matrix?: VeMatrixPayload; message?: string }>(
      "/api/optimizer/restore_autosave",
      { method: "POST" }
    );
  },

  async uploadDatalog(file: File) {
    const form = new FormData();
    form.append("file", file);
    return jsonFetch<{
      status: string;
      filename?: string;
      path?: string;
      matrix?: VeMatrixPayload;
      message?: string;
    }>("/api/datalog/upload", { method: "POST", body: form });
  },

  discoverTerx(): Promise<TerxDiscoverResponse> {
    return jsonFetch("/api/terx/discover");
  },

  loadTerx(path: string) {
    return jsonFetch<{ status: string; message?: string; matrix?: VeMatrixPayload }>("/api/terx/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
  },

  async uploadTerx(file: File) {
    const form = new FormData();
    form.append("file", file);
    return jsonFetch<{
      status: string;
      filename?: string;
      path?: string;
      matrix?: VeMatrixPayload;
      message?: string;
    }>("/api/terx/upload", { method: "POST", body: form });
  },

  exportTerx(
    includeLearn = true,
    sourcePath?: string | null,
    boostSafetyExtrapolate = false,
    applyKnockSparkPull = false
  ) {
    return jsonFetch<{
      status: string;
      filename?: string;
      output_filename?: string;
      output_path?: string;
      spark_patched?: boolean;
      knock_cells_pulled?: number;
      message?: string;
    }>("/api/terx/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        include_learn: includeLearn,
        source_path: sourcePath || undefined,
        boost_safety_extrapolate: boostSafetyExtrapolate,
        apply_knock_spark_pull: applyKnockSparkPull,
      }),
    });
  },

  smoothVeCells(
    cells: Array<[number, number]>,
    strength = 0.5,
    includeLearn = true,
    boostSafetyExtrapolate = false
  ) {
    return jsonFetch<{ status: string; matrix: VeMatrixPayload; message?: string }>("/api/optimizer/smooth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        cells,
        strength,
        include_learn: includeLearn,
        boost_safety_extrapolate: boostSafetyExtrapolate,
      }),
    });
  },

  nudgeVeCells(
    cells: Array<[number, number]>,
    pctDelta: number,
    includeLearn = true,
    boostSafetyExtrapolate = false
  ) {
    return jsonFetch<{ status: string; matrix: VeMatrixPayload; message?: string }>("/api/optimizer/nudge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        cells,
        pct_delta: pctDelta,
        include_learn: includeLearn,
        boost_safety_extrapolate: boostSafetyExtrapolate,
      }),
    });
  },

  discoverDatalogs() {
    return jsonFetch<{ datalogs: DiscoveredDatalogEntry[]; tunes: DiscoveredDatalogEntry[] }>("/api/datalogs/discover");
  },

  ingestDatalogByPath(path: string) {
    return jsonFetch<{ status: string; matrix?: VeMatrixPayload; message?: string }>("/api/optimizer/ingest_datalog", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
  },

  getReplayFrames(path?: string, maxFrames = 500): Promise<ReplayDataPayload> {
    return jsonFetch("/api/datalogs/replay_frames", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: path || undefined, max_frames: maxFrames }),
    });
  },

  startRunLog(name = "street_pass") {
    return jsonFetch<{ status: string; session_id: number; name: string }>(
      `/api/log/start?name=${encodeURIComponent(name)}`,
      { method: "POST" }
    );
  },

  stopRunLog() {
    return jsonFetch<{ status: string; session_id?: number; message?: string }>("/api/log/stop", {
      method: "POST",
    });
  },

  getRunLogStatus() {
    return jsonFetch<{ logging: boolean; session: RunLogSession | null }>("/api/log/status");
  },

  getRunLogSessions() {
    return jsonFetch<{ sessions: RunLogSession[] }>("/api/log/sessions");
  },

  getStartupPresets() {
    return jsonFetch<{ status: string; presets: StartupPreset[] }>("/api/startup/presets");
  },

  generateStartupTune(spec: StartupBuildSpec): Promise<StartupTuneResponse> {
    return jsonFetch("/api/startup/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec),
    });
  },

  applyStartupToStudio(spec: StartupBuildSpec) {
    return jsonFetch<{
      status: string;
      message: string;
      startup: StartupTuneResponse;
      matrix: VeMatrixPayload;
    }>("/api/startup/apply_studio", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec),
    });
  },

  patchStartupIntoTerx(
    spec: StartupBuildSpec,
    options?: { source_path?: string | null; update_fuel_axes?: boolean; patch_spark?: boolean }
  ) {
    return jsonFetch<{
      status: string;
      message?: string;
      output_filename?: string;
      output_path?: string;
      crc?: string;
      spark_patched?: boolean;
      download_url?: string;
      matrix?: VeMatrixPayload;
    }>("/api/startup/patch_terx", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...spec,
        source_path: options?.source_path || undefined,
        update_fuel_axes: Boolean(options?.update_fuel_axes),
        patch_spark: options?.patch_spark ?? true,
      }),
    });
  },

  async downloadStartupGuideHtml(spec: StartupBuildSpec): Promise<{ blob: Blob; filename: string }> {
    const res = await fetch("/api/startup/export_guide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(spec),
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}: Failed to export startup guide.`);
    }
    const disp = res.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : "holley_startup_guide.html";
    return { blob: await res.blob(), filename };
  },

  getVehicleProfile() {
    return jsonFetch<{ status: string; profile: VehicleProfileData; config_path: string }>("/api/profile");
  },

  saveVehicleProfile(profile: VehicleProfileData, saveToConfig = true) {
    return jsonFetch<{
      status: string;
      message: string;
      profile: VehicleProfileData;
      saved_config_path?: string | null;
      matrix?: VeMatrixPayload;
    }>("/api/profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...profile, save_to_config: saveToConfig }),
    });
  },
};
