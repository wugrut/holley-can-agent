# AI Architecture & Calibration Reasoning Specification
### Google Gemini 4 Agentic Calibration Co-Driver for Holley Terminator X / X MAX

**System:** Holley EFI Intelligence Copilot  
**Tier:** Agentic AI Reasoning & Calibration Decision-Support  
**Backend:** Official `google-genai` SDK (`gemini-4-hydrogen` / `gemini-4-neon` / `gemini-4-carbon` / `gemini-3.8-flash`) + Deterministic Offline Fallback  
**Target Platform:** Universal Holley Terminator X & Terminator X MAX (Vehicle Profile Driven by `config.yaml`)

---

## 1. Safety Firewall & Architectural Boundary

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        PHYSICAL CONTROL BOUNDARY                        │
│                                                                         │
│   HOLLEY ECU ◄───► [ Metri-Pack CAN 1 ] ◄───► [ Datalog .dl / .dlz ]    │
│                               ▲                                         │
│                               │ HARDWARE FIREWALL: ZERO WRITE ACCESS    │
│                               ▼                                         │
│                 [ Deterministic Calibration Core ]                      │
│                  - 16×16 Bilinear VE Matrix Optimizer                   │
│                  - Physics-Based Startup Base Tune Generator            │
│                  - Post-Pull WOT Slicer & Bank 1/2 Wideband Auditor     │
│                  - 1:1 Boost-Referenced Rail Differential Auditor       │
│                  - Transmission Converter Slip & Staging Analyzer       │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Typed Python Tool Execution
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│               GEMINI 4 AGENTIC REASONING ENGINE                         │
│                                                                         │
│   [ Google GenAI SDK ] ── Gemini 4 Hydrogen / Neon / Carbon / 3.8 Flash │
│   [ DPAPI Key Store  ] ── Windows CryptProtectData (no localStorage)    │
│                               ▲                                         │
│                               ▼                                         │
│                 [ Grounded Domain Tools ]                               │
│                 - get_vehicle_specs()                                   │
│                 - analyze_datalog(path)                                 │
│                 - audit_fuel_system(path)                               │
│                 - get_ve_recommendations(include_learn)                 │
│                 - list_available_datalogs()                             │
└─────────────────────────────────────────────────────────────────────────┘
```

### Non-Negotiable Invariants
1. **Zero Actuation / Zero Calibration Flashing:** The AI layer has no code pathways, network endpoints, or privileges to transmit ECU flash commands or modify live ECU tables over CAN.
2. **Deterministic Tool Gating (Zero Hallucination):** Every numerical telemetry metric (RPM, AFR, boost PSI, rail differential, VE corrections, knock retard) originates from executed deterministic tools.
3. **Resilient Fallback & Transparency:** Requests enforce a 45-second timeout with fallback chaining to `gemini-3.8-flash`, and fall back cleanly to the local deterministic engine (`CopilotService`) with an explicit `OFFLINE FALLBACK` badge in the UI whenever no API key or internet connection is available.
4. **Encrypted Key Storage:** API keys are stored encrypted server-side via Windows DPAPI (`holley_can/key_store.py`) and rendered chat responses pass through an XSS-safe Markdown renderer (`MarkdownBody.tsx`).

---

## 2. Dynamic Vehicle Profile Grounding (`config.yaml`)

The Gemini system instruction is dynamically seeded from the active `vehicle:` block in [`config.yaml`](../config.yaml) so the same application adapts cleanly to any Terminator X / X MAX build (NA, turbo, supercharged, gasoline or E85, manual or electronic auto).

An optional worked example for a turbocharged LS build (1980 Ford Fairmont 4.8L LS + 4L80E) is provided in [`config.fairmont.example.yaml`](../config.fairmont.example.yaml).

---

## 3. Grounded Agentic Tools & Studio Workflows

The `GeminiAgent` registers Python callable tools with `google.genai.types.GenerateContentConfig(tools=[...])`:

- **`audit_fuel_system(file_path)`**: Verifies 1:1 boost-referenced rail pressure differential ($P_{\text{fuel}} - P_{\text{boost}} \approx P_{\text{base}}$) and flags rail pressure sag (`> 3.0 PSI` drop) before any fuel table increase.
- **`get_ve_recommendations(include_learn=True)`**: Returns the 16×16 bilinear VE cell hit matrix, transient/cold/high-IAT exclusions, top rich/lean deltas, optional add-only boost safety projections, and Holley `Ctrl+V` TSV export.
- **`analyze_datalog(file_path)`**: Parses Terminator X V3 (`0x0095365F`, 2512 bytes/row) and Holley V6 (`0x0085F41F`, 4120 bytes/row) binary `.dl`/`.dlz` files via NumPy-accelerated decompression.
- **Multi-Cell Region & Startup Build Review**: In **Tuning Studio**, drag-selecting or `Shift+Clicking` any rectangular VE region sends exact cell stats (`base`, `recommended`, `trim %`, `hits`, `AFR/target`, `FP warnings`, `knock`) to Gemini. In the **🛠️ Startup Tune** tab, clicking **✨ Ask Gemini Review** sends the full new-build spec, IDC% calculation, and generated idle/WOT/boost targets for first-fire coaching.

---

## 4. Zero-Touch Auto-Pilot Integration

When `AutoHandoffWatcher` detects a newly saved Holley datalog:
1. Slices WOT intervals and builds a post-pull scorecard with pull-to-pull comparison and Bank 1/2 wideband checks.
2. Ingests steady-state samples into `VETableOptimizer` and autosaves session state.
3. Dispatches an automated post-pull engineering audit prompt to Gemini 4 and pushes the Markdown-formatted verdict over WebSocket to Tuning Studio with optional audio chime & voice announcement.
