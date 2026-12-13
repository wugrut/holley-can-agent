# Product Roadmap & Implementation Milestones

**Product:** Holley EFI Intelligence Copilot  
**Status:** Active Production / Field Testing  
**Current Milestone:** Phase 11 (In-Vehicle Field Validation & Next-Gen Tuner Tools)  
**Last Updated:** December 2026

---

## 1. Status Taxonomy

* **`IMPLEMENTED`**: Code is written, linted (`ruff`), tested (`pytest`), and pushed.
* **`FIXTURE_VERIFIED`**: Validated by automated unit/integration tests against synthetic and real binary fixtures (**163 passing**).
* **`HARDWARE_VERIFIED`**: Empirically validated with physical CAN bus traces or official Holley 558-443 cable.
* **`IN_PROGRESS`**: Active field validation or next-wave enhancements.
* **`FUTURE`**: Planned for upcoming release cycles.

---

## 2. Completed Phases (Phases 0–10)

### Phase 0–3: Foundation, Native Holley WinUSB HAL, Protocol & Binary Datalogs
* **Status:** `IMPLEMENTED` / `HARDWARE_VERIFIED`
* Native WinUSB driver for official Holley 558-443 cable, PEAK PCAN-USB, CANable SLCAN, and Virtual Simulator.
* 29-bit HEFI/Racepak CAN decoder with hardware circuit fault bitfields (`SHORT GND`, `OPEN CKT`, `OOR`).
* NumPy-vectorized `.dl`/`.dlz` binary decompressor (Terminator X V3 & Holley V6) with parsed-log LRU cache.

### Phase 4: Terminator X-Aligned 16×16 VE Optimizer & `.terx` Binary Engine
* **Status:** `IMPLEMENTED` / `FIXTURE_VERIFIED`
* 4-cell bilinear VE attribution, transient/ECT/high-IAT (`>165°F`)/DFCO/staging rejection, `-3.0 PSI` fuel-rail sag interlock, Learn table folding, and opt-in **Add-Only Boost Safety Extrapolation** (`>105 kPa`).
* Reverse-engineered `.terx` binary parser & writer (`Chunk 0x00A7` Fuel VE/axes + `Chunk 0x00A1` Base Spark + IEEE 802.3 CRC-32 recalculation).
* Session autosave/restore, revision undo snapshots, Bank 1/2 wideband imbalance audit, knock-driven timing pull advisor, and standalone HTML session report export.

### Phase 5: Grounded Gemini 4 AI Co-Driver & Security Hardening
* **Status:** `IMPLEMENTED` / `FIXTURE_VERIFIED`
* Upgraded to **Google Gemini 4** (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.8-flash`) via `google-genai` SDK with grounded deterministic tools, 45s timeout, fallback chain, and explicit offline-fallback disclosure badges.
* Windows DPAPI server-side encrypted API key storage (`holley_can/key_store.py`), loopback-by-default binding, optional `X-API-Token` LAN guard, and path allow-listing.

### Phase 6–8: Modern React/TypeScript Frontend, Console-Free Native Desktop `.exe` & Auto-Handoff
* **Status:** `IMPLEMENTED` / `FIXTURE_VERIFIED`
* Consolidated FastAPI backend (`bootstrap.py`, `schemas.py`, `routes/`) + Vite/React 19/TypeScript frontend.
* Console-free standalone `Holley_EFI_Copilot.exe` (`pywebview` Edge WebView2 + PyInstaller `--noconsole` / `runw.exe`) with clean server shutdown, clean-slate startup defaults, and automatic Google Drive sync.
* True automatic WinUSB yield/reclaim when `Terminator X.exe` opens or closes + `AutoHandoffWatcher` datalog monitoring.

### Phase 9: Terminator X V3 UX Overhaul & Startup Tune Picker
* **Status:** `IMPLEMENTED` / `FIXTURE_VERIFIED`
* Generalized for all Holley Terminator X / X MAX builds (`config.yaml` default + `config.fairmont.example.yaml`).
* Terminator X V3 carbon/crimson theme + rainbow 2D value/trim heatmap (`🌈 Value Map` / `🎯 Trim Map`), live cell tracer crosshair + 4-cell bracket, and drag/`Shift+Click` multi-cell Gemini analysis.
* Clickable header **CAN Hardware & Simulator Connection Manager** drawer, XSS-safe Markdown AI chat with auto-scroll, streamlined VE toolbars, and **Startup Open Tune (`.terx`) Prompt Modal** backed by a native Win32 file browser (`DesktopJsApi.browse_terx`).

### Phase 10: New-Build Startup Base Tune Generator (`🛠️ Startup Tune` Tab)
* **Status:** `IMPLEMENTED` / `FIXTURE_VERIFIED`
* Offline physics-based safe first-fire base calibration generator (`holley_can/tuning/startup_builder.py` + `routes/startup.py` + `StartupTunePanel.tsx`).
* 5 starter presets + full engine/induction/fuel/ignition/drivetrain form, automatic Est. HP / Peak IDC% / MAP sensor headroom preflight warnings, conservative 16×16 Base Fuel VE, Base Spark Timing, and Target AFR rainbow previews, cold-start/cranking/IAC & 4L60E/4L80E shift baselines, and Terminator X V3 Wizard checklists.
* 1-click **Load Into Tuning Studio**, **Patch Into `.terx`** (bilinearly resampled VE + Spark with verified CRC-32), `Ctrl+V` TSV copy, Gemini 4 build review, and printable HTML garage sheet export.

---

## 3. Active & Upcoming Roadmap

### Phase 11: In-Vehicle Track & Dyno Validation (`IN_PROGRESS`)
- [x] Holley 558-443 USB-CAN preflight, live telemetry, and `.dlz`/`.terx` verification.
- [x] Automatic WinUSB yield/reclaim and zero-touch datalog ingestion validation.
- [ ] Live track pass datalog capture, transbrake launch evaluation, and multi-pass learn convergence tracking.

### Phase 12: Next-Wave Tuner Enhancements (`FUTURE`)
- **Datalog Timeline Replay Scrubber**: Play/scrub any `.dl`/`.dlz` log across the 16×16 live cell tracer and gauges frame-by-frame.
- **Virtual Street / Track Dyno**: Estimate wheel HP/TQ curves from RPM/VSS acceleration, vehicle weight, and gear ratios.
- **Unit & Profile UI Preferences**: One-click °F/°C, kPa/PSI, and AFR/Lambda display toggles plus in-app `config.yaml` vehicle profile editor.
- **Multi-ECU Expansion**: Extend parsers & CAN decoders to Holley Dominator/HP, Haltech, and FuelTech.
