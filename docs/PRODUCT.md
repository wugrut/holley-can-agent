# Product Requirements & Philosophy — EFI Intelligence Copilot

**Target Platform:** Holley Terminator X & Terminator X MAX (Generalized Multi-Build EFI Core)  
**Status:** Active Production / Field Testing  
**Last Updated:** December 2026

---

## 1. Product Mission & Vision

**Holley EFI Intelligence Copilot** is an AI-powered calibration companion, startup-tune builder, live digital HUD, and diagnostic auditor built around **Holley Terminator X / Terminator X MAX** as its blueprint.

### Core Philosophy

> **Holley provides ECU control and raw data capture.**  
> **EFI Intelligence Copilot gets new builds running safely, explains what live and logged data mean, optimizes 16×16 Fuel VE & Spark tables, catches mechanical/fuel-system faults early, and acts as an expert calibration co-driver.**

The product is **NOT** an autonomous ECU flasher. Instead, it eliminates the gap between raw data capture and confident tuning decisions — whether you are firing a brand-new engine for the first time or dialing in high-boost passes at the track.

---

## 2. Core User Workflows

### Workflow A: Existing Build — Open Tune, Log & Refine
1. **Launch & Open Tune Prompt:** Double-click `Holley_EFI_Copilot.exe` (console-free native desktop window). The **Open Terminator X Tune (`.terx`)** modal opens automatically so you can pick a discovered calibration, browse your PC via the native Windows file picker, or drag-and-drop a `.terx` file.
2. **Connect or Auto-Watch:** Click **`🔌 CAN / Auto-Watch`** in the header to stream live from the Holley 558-443 cable (or run the offline Simulator Demo), or let `AutoHandoffWatcher` automatically yield the cable to `Terminator X.exe` and ingest saved `.dl`/`.dlz` datalogs in `<1.5 s`.
3. **Inspect & Optimize:** Watch the live operating-cell tracer move across the Terminator X V3 rainbow 16×16 table, inspect trims/knock, drag-select any block of cells for Gemini 4 zone analysis, and toggle **Fold Fuel Learn %** or **Boost Safety (+Fuel)**.
4. **Save or Paste:** Click **`💾 Save .terx Tune`** (writes a brand-new CRC-32-verified `<tune>_copilot_vN.terx` right next to your original tune) or **`📋 Copy VE (Ctrl+V)`** straight into Terminator X V3.

### Workflow B: New Build — Safe First-Fire Startup Tune
1. Click the **`🛠️ Startup Tune`** tab (or **🛠️ New Build? Startup Tune** inside the startup prompt).
2. Choose a starter preset or enter engine, cam, boost/MAP, fuel/injector, trigger, and transmission specs.
3. Review the automatic **Preflight IDC% & MAP Headroom Audit**, conservative safe-rich **16×16 Base VE**, **Base Spark**, **Target AFR**, **Cold-Start / Idle / Transmission schedules**, and **Terminator X V3 Wizard Checklist**.
4. Click **`🎯 Load Into Tuning Studio`**, **`💾 Patch Into .terx`**, **`📋 Copy VE / Spark / AFR`**, **`✨ Ask Gemini Review`**, or **`📄 Printable Guide`**.

---

## 3. Strict Safety & Engineering Principles

1. **Zero ECU Flashing (Read-Only CAN Invariant):** Never writes calibration packets or flashes ECU EEPROM over CAN. All `.terx` outputs are non-destructive versioned local files (`*_copilot_vN.terx`, `*_startup_vN.terx`) with recomputed IEEE 802.3 CRC-32 checksums.
2. **Deterministic Physics First, AI Second:** All VE math, transient/thermal/rail-pressure filtering, IDC% sizing, and startup baseline tables run deterministically offline in Python. Gemini 4 reads live/logged numbers exclusively through grounded tools.
3. **Conservative First-Fire & Pass Safeguards:**
   - Startup Base VE includes a `+6–8%` rich safety buffer under load; Startup Spark uses conservative timing and boost retard.
   - VE Optimizer caps per-pass cell changes at `±5%`, holds low-sample cells (`<5` steady hits), enforces a `-3.0 PSI` fuel-pressure sag interlock, and keeps boost extrapolation strictly add-only (`+fuel`).

---

## 4. Feature Matrix

- **Native Console-Free Desktop App (`Holley_EFI_Copilot.exe`)**: `pywebview` Edge WebView2 window (`runw.exe`), clean server shutdown on close, Win32 native `.terx` file browser, clean-slate startup defaults.
- **Startup Tune Picker Modal**: Auto-prompts on launch when no `.terx` is loaded, displays discovered Holley folders, search filter, CRC status, modified timestamps, `★ LAST USED` sorting, drag-and-drop, and startup toggle preference.
- **Workspace 1 — `⚡ Live Dash`**: 4 presets (*Drag Strip*, *Street Cruiser*, *Dyno / Tuning*, *Sensor Health*) + *Custom* layout, 4 gauge styles, pre-pass checklist, and 29-bit sensor circuit fault decoding.
- **Workspace 2 — `🎯 Tuning Studio`**:
  - Gemini 4 (`gemini-4-hydrogen` / `neon` / `carbon` / `3.8-flash`) chat with XSS-safe Markdown formatting, auto-scroll, DPAPI-encrypted API key storage, and explicit offline-fallback badge.
  - Terminator X V3 Rainbow 16×16 `Fuel VE` & `Spark & Knock` table views (`🌈 Value Map` / `🎯 Trim Map`), live cell tracer + 4-cell interpolation bracket, drag/`Shift+Click` multi-cell AI analysis, WOT pull telemetry chart, Bank 1/2 imbalance alerts, session autosave/restore, revision undo, and standalone HTML session report export.
- **Workspace 3 — `🛠️ Startup Tune`**: 5 starter templates, full engine/drivetrain spec form, HP/IDC%/MAP preflight audit, 16×16 Base VE/Spark/Target AFR rainbow preview, cold-start/cranking/IAC & 4L60E/4L80E shift baselines, Terminator X V3 Wizard checklist, Studio loader, `.terx` VE+Spark patcher, Gemini review handoff, and printable HTML garage sheet.
- **CAN Connection Manager & Auto-Handoff**: Header drawer to connect Holley 558-443 cable, launch Simulator Demo, or scan adapters; automatic WinUSB yield/reclaim around `Terminator X.exe`.

---

## 5. Non-Goals

1. **Direct ECU Flashing Over CAN:** Calibrations are always transferred to the ECU via official Holley Terminator X software.
2. **Hardcoded Single-Car Lock-In:** Ships generalized for all Holley Terminator X / X MAX vehicles via `config.yaml` (with `config.fairmont.example.yaml` as an optional worked example).
