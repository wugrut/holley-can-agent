import type {
  ChannelsCatalogResponse,
  CopilotAskResponse,
  CopilotStatusResponse,
  HardwareAdaptersResponse,
  HardwareStatusResponse,
  TerxDiscoverResponse,
  TuneRevision,
  VeMatrixPayload,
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

  exportTerx(includeLearn = true, sourcePath?: string | null, boostSafetyExtrapolate = false) {
    return jsonFetch<{
      status: string;
      filename?: string;
      output_path?: string;
      message?: string;
    }>("/api/terx/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        include_learn: includeLearn,
        source_path: sourcePath || undefined,
        boost_safety_extrapolate: boostSafetyExtrapolate,
      }),
    });
  },
};
