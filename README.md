# Holley EFI Intelligence Copilot
### Agentic AI Calibration, Live Telemetry, Startup Tune & Diagnostics Studio for Holley Terminator X / X MAX
*Universal companion for any Holley Terminator X or Terminator X MAX build — NA, Turbo, Supercharged, Pump Gas, or Flex-Fuel / E85*

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Frontend: React + TypeScript](https://img.shields.io/badge/UI-React_%2B_TypeScript-61DAFB.svg)](https://react.dev/)
[![Google GenAI: Gemini 4](https://img.shields.io/badge/AI-Google_Gemini_4-4285F4.svg)](https://aistudio.google.com/)
[![Executable: Standalone .EXE](https://img.shields.io/badge/Windows-Native_Desktop_.EXE-00e676.svg)]()
[![Tests: 170 Passing](https://img.shields.io/badge/Tests-170%2F170_Passing-brightgreen.svg)]()

---

## ⚡ BLUF (Bottom Line Up Front)

**Holley EFI Intelligence Copilot** is a Terminator X V3-aligned calibration, telemetry, and diagnostics companion that combines a **Customizable Live Digital HUD**, a **16×16 Fuel VE & Spark/Knock Tuning Studio** powered by **Google Gemini 4**, and a **Physics-Based Startup Tune Generator** for brand-new builds.

1. **Console-Free Native Desktop App (`Holley_EFI_Copilot.exe`)**:
   - Zero installation, zero Python/Node, and zero background console windows on your tuning laptop.
   - Double-click **`Holley_EFI_Copilot.exe`** to open a dedicated Terminator X-styled Windows Edge WebView2 desktop window (`pywebview`) with automatic server shutdown when closed (use `--browser` for a browser tab or `--no-browser` for headless mode).
   - **Clean-Slate Startup & Tune Picker Prompt**: Starts cleanly without preloading old/test datalogs and automatically prompts you to open the `.terx` calibration you want to work on (with a native Windows file browser, drag-and-drop, folder discovery, and `★ LAST USED` quick-pick — or one click into **New Build? Startup Tune**).
2. **Three Dedicated Workspaces (Vite + React 19 + TypeScript)**:
   - **`⚡ Live Dash`**: High-contrast digital instrument cluster with 4 presets (*Drag Strip*, *Street Cruiser*, *Dyno / Tuning*, *Sensor Health*) + saved *Custom* layout, 4 gauge styles (Radial Dial, Linear Bar, Digital Stat Box, Rolling Sparkline), and real-time hardware circuit fault badges.
   - **`🎯 Tuning Studio`**: Dual-panel **Gemini 4 Calibration Copilot** (with Markdown formatting & auto-scroll) + **`[⛽ 16×16 Fuel VE | ⚡ Spark & Knock]`** table studio featuring:
     - **Terminator X V3 Rainbow 2D Heatmap**: Authentic royal-blue MAP/RPM axes and full rainbow spectrum (`🌈 Value Map` / `🎯 Trim Map` toggle).
     - **Real-Time Live Cell Tracer**: High-contrast crimson highlight on the active `RPM × MAP kPa` cell + 4-cell interpolation bracket while streaming live CAN.
     - **Multi-Cell Region Selection**: Click-and-drag or `Shift+Click` any rectangular block of cells and click **`✨ Ask Gemini About N Cells`** for zone-level trend and smoothness analysis.
     - **4-Cell Bilinear VE Attribution**: Matches Terminator X ECU interpolation across straddling cells with `-3.0 PSI` fuel-pressure sag interlock, MAT/high-IAT (`> 165°F`) rejection, session autosave/restore, and revision rollback.
     - **Opt-In Add-Only Boost Safety Extrapolation**: Carries strictly positive (`+fuel`) trims upward into unvisited boost rows (`> 105 kPa`) so unexpected boost spikes land rich, never lean.
     - **Interactive Smooth & Cell Nudge + Knock Spark Pulls**: Drag-select any VE zone to apply Terminator X-style 2D **`🌊 Smooth`**, **`±1% / ±2%`** fine nudges, or opt-in **`⚡ Pull Knock Timing`** into Chunk `0x00A1` on `.terx` save.
     - **Datalog Browser, Timeline Replay Scrubber & Virtual Dyno**: Pick any saved `.dl`/`.dlz` pass to scrub/play back live across both **Live Dash** gauges and the **16×16 Live Cell Tracer**, record live CAN passes to CSV, and view **Virtual Dyno (WHP / WTQ)** curves right inside the WOT Pull Chart.
   - **`🛠️ Startup Tune`**: Offline physics-based safe first-fire calibration generator for new builds:
     - Enter engine family, displacement, compression, heads, cam profile, aspiration/boost, MAP sensor, fuel type, injector size/pressure, ignition trigger, and transmission (Manual / Non-ECU Auto / 4L60E / 4L80E) — or load one of 5 starter presets.
     - Computes estimated flywheel HP, effective injector flow, and **Peak Injector Duty Cycle (IDC%)**, flagging undersized injectors, undersized MAP sensors, and pump-gas boost risks before first fire.
     - Generates conservative safe-rich **16×16 Base Fuel VE**, **16×16 Base Spark Timing**, **16×16 Target AFR**, **Cold-Start / Idle / Transmission schedules**, and a **Terminator X V3 Wizard Checklist**.
     - Load directly into **Tuning Studio**, copy any table via `Ctrl+V`, patch VE & Spark directly into a CRC-verified `.terx` clone (`*_startup_vN.terx`), ask Gemini 4 to review the build, or export a printable HTML garage build sheet.
3. **Interactive CAN Connection Manager & Automatic WinUSB Handoff**:
   - Click the **`🔌 CAN / Auto-Watch`** pill in the header to inspect adapter state, connect the Holley 558-443 USB-CAN cable, start the offline **Simulator Demo**, or scan detected CAN adapters.
   - Automatically **yields** the Holley WinUSB cable when `Terminator X.exe` opens and **reclaims** live CAN streaming after it closes.
   - Monitors `Documents\Holley\Terminator X V3\Data Logs\`, configured cloud folders, and handheld SD cards with NumPy-accelerated `.dlz` decompression and LRU caching.
4. **Direct `.terx` Tune File Saving & 1-Click `Ctrl+V`**:
   - Save calibrated VE/Spark tables directly into a new versioned `.terx` file (`*_copilot_vN.terx` / `*_startup_vN.terx`) with automatic IEEE 802.3 CRC-32 recalculation, or copy tables directly to clipboard for `Ctrl+V` paste into Terminator X V3.
5. **DPAPI Key Security & Persistent Diagnostics**:
   - Gemini API keys are stored encrypted server-side via Windows DPAPI (`holley_can/key_store.py`) rather than browser `localStorage`; loopback-only (`127.0.0.1`) by default with optional `X-API-Token` LAN guard.
   - One-click **`🩺 Log`** button in the header copies a complete hardware diagnostic snapshot straight to your clipboard.

---

## 🖥️ Studio Architecture: Three Dedicated Workspaces

```text
╔═════════════════════════════════════════════════════════════════════════════════════════════╗
║ ⚡ HOLLEY EFI COPILOT   [⚡ Live Dash] [🎯 Tuning Studio] [🛠️ Startup Tune]  🔌 CAN  🔑 AI 🩺 ║
╚═════════════════════════════════════════════════════════════════════════════════════════════╝

WORKSPACE 1: ⚡ LIVE DASH (Full-Screen Digital Instrumentation HUD)
  • Presets: [🏁 Drag Strip] [🚗 Street Cruiser] [🎯 Dyno / Tuning] [🩺 Sensor Health] + Custom
  • 4 Gauge Styles (Radial Dial, Linear Bar, Stat Box, Rolling Sparkline) + 29-bit circuit fault badges

WORKSPACE 2: 🎯 TUNING STUDIO (AI Co-Driver + 16×16 VE & Spark/Knock Studio)
  • Left:  Gemini 4 chat (formatted Markdown + auto-scroll), model selector, quick prompts, .dl/.dlz dropzone
  • Right: Terminator X V3 Rainbow 16×16 VE / Spark & Knock grid, Live Cell Tracer, Drag-Select AI analysis,
           WOT Pull Chart, Fold Fuel Learn %, Boost Safety (+Fuel), Save .terx / Copy Ctrl+V / Export Report

WORKSPACE 3: 🛠️ STARTUP TUNE (New Build Safe First-Fire Calibration Generator)
  • Left:  5 starter presets + Engine, Induction/MAP, Fuel/Injectors, Ignition & Drivetrain specification form
  • Right: Est. HP & Peak IDC% preflight audit, 16×16 Base VE / Base Spark / Target AFR rainbow preview,
           Cold-Start & 4L60E/4L80E schedules, Terminator X Wizard checklist, Load to Studio / Patch .terx / HTML Guide
```

---

## 🏎️ Vehicle Profile Configuration (`config.yaml`)

Holley EFI Intelligence Copilot ships generalized out of the box for **any** Holley Terminator X / X MAX build. All safety thresholds, fuel pressure targets, gear/tire physics, and Gemini AI context are driven by the `vehicle:` section in [`config.yaml`](config.yaml):

- **Fuel System**: Base rail pressure (e.g., `43.5 PSI` or `58.0 PSI` 1:1 boost-referenced), injector sizing, gasoline AFR or Lambda / Flex-Fuel E85.
- **Engine & Induction**: Naturally aspirated, turbo, or supercharged; configurable RPM redline, coolant learning floor (`min_coolant_f`), and boost limits (pump gas vs. E85).
- **Drivetrain**: Manual or electronic automatic (e.g., 4L80E / 4L60E) gear ratios, final drive ratio, and tire diameter for converter slip and shift calculations.
- **Calibration Axes**: Automatically adopts the exact 16×16 MAP & RPM breakpoints from whatever `.terx` file you open (or from a generated Startup Tune).

<details>
<summary><strong>Example Vehicle Profile (<code>config.fairmont.example.yaml</code>)</strong></summary>

The repository includes [`config.fairmont.example.yaml`](config.fairmont.example.yaml) as a real-world example of a detailed custom build profile (1980 Ford Fairmont Turbo 4.8L LS + 4L80E, 58 PSI boost-referenced rail, Deka 80 lb/hr injectors, 3.73 gear). Copy or adapt it into `config.yaml` for any vehicle.

</details>

---

## 🤖 Gemini 4 Agentic Capabilities

The AI layer uses Google's official `google-genai` SDK targeting **Gemini 4 Hydrogen** (`gemini-4-hydrogen`, default) with live model switching in Tuning Studio between **Gemini 4 Hydrogen**, **Gemini 4 Neon** (`gemini-4-neon`), **Gemini 4 Carbon** (`gemini-4-carbon`), and **Gemini 3.8 Flash** (`gemini-3.8-flash`), backed by a 45-second timeout, automatic fallback chain, and explicit offline-fallback disclosure badges.

Rather than hallucinating numbers, Gemini calls **grounded, deterministic Python tools**:

1. **`audit_fuel_system()`**: Verifies 1:1 boost-referenced rail pressure differential ($P_{\text{fuel}} - P_{\text{boost}} \approx P_{\text{base}}$) and flags rail sag (`> 3.0 PSI` drop) before adding VE.
2. **`get_ve_recommendations(include_learn=True)`**: Computes 4-cell bilinear 16×16 VE recommendations with transient filtering ($|d\text{TPS}/dt| > 25\%/\text{s}$, $|d\text{MAP}/dt| > 65\text{ kPa/s}$), thermal gating ($\text{ECT} < 160^\circ\text{F}$, $\text{IAT} > 165^\circ\text{F}$), DFCO rejection, Learn folding, and optional add-only boost safety extrapolation.
3. **`analyze_datalog(file_path)`**: Native binary decompressor & parser for Holley `.dl` and `.dlz` files (Terminator X V3 2512-byte and Holley V6 4120-byte layouts).
4. **`audit_drivetrain_and_staging()`**: Evaluates automatic transmission gear progression, torque converter slip, and launch/transbrake staging intervals.

---

## 🚀 Quickstart: Running on Your Tuning Laptop

### Option 1: Standalone Single Executable (No Python or Node Required)
1. Copy **`Holley_EFI_Copilot.exe`** to your tuning laptop (or run from your synced Holley folder / extracted portable ZIP).
2. Double-click **`Holley_EFI_Copilot.exe`**.
3. The console-free desktop window opens and prompts you to open the `.terx` tune you want to work on (or click **🛠️ New Build? Startup Tune** for a fresh build).
4. *(Optional)* Click **🔑 Set AI Key** in the header and paste your Google Gemini API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (encrypted via Windows DPAPI). Without a key, the app runs 100% offline using its deterministic calibration & startup physics engines.

### Option 2: Running from Source (Python + Vite/React Frontend)
```bash
git clone https://github.com/wugrut/holley-can-agent.git
cd holley-can-agent

pip install -r requirements.txt

# Run the native desktop studio (clean slate, Holley WinUSB default)
python portable_entry.py dashboard --port 8420

# Optional flags:
#   --interface simulator   # Stream virtual ECU demo data
#   --browser               # Open in default web browser instead of native window
#   --no-browser            # Headless server mode
#   --preload-latest        # Preload newest .dl/.dlz on disk at startup

# Frontend development & production build (compiles into holley_can/static/)
cd frontend && npm install && npm run dev
npm run build
```

---

## 🧪 Automated Test Suite & Linting

```bash
ruff check .
pytest -q
```

```text
All checks passed!
170 passed in 5.56s
```

---

## 📄 Documentation Directory

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture, modular backend/frontend tree, desktop shell, and security invariants.
- [`docs/AI_ARCHITECTURE.md`](docs/AI_ARCHITECTURE.md) — Grounded Gemini 4 reasoning layer, tool calling schemas, and offline fallback design.
- [`docs/PRODUCT.md`](docs/PRODUCT.md) — Product requirements, workflows, and feature matrix.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Completed milestones and upcoming enhancements.
- [`docs/HOLLEY_CAN_PROTOCOL_REVERSED.md`](docs/HOLLEY_CAN_PROTOCOL_REVERSED.md) — Reverse-engineered 29-bit CAN arbitration, RPC multi-frame streaming, and sensor fault bitfields.
- [`docs/CAN_PROTOCOL.md`](docs/CAN_PROTOCOL.md) — Holley HEFI & Racepak 1 Mbps CAN channel specifications.
- [`docs/HOLLEY_USB_CAN_INTERFACE.md`](docs/HOLLEY_USB_CAN_INTERFACE.md) — Native WinUSB transport for the Holley 558-443 cable.
- [`FIELD_GUIDE.md`](FIELD_GUIDE.md) — Trackside tuning, wiring safety, and startup-tune field manual.

---

## ⚖️ License & Passive Safety Invariant

Distributed under the MIT License.

**Read-Only Calibration Safety Invariant:** Holley EFI Intelligence Copilot **never** flashes ECU EEPROM or modifies live ECU tables over CAN. Over the Holley 558-443 USB-CAN cable, it passively listens to `0x1E...` HEFI/Racepak broadcasts and—when broadcasts are absent—performs read-only Bus-1 RPC monitor polling (`cmd 0x44`, disableable via `HOLLEY_AUTO_MONITOR_POLL=0` for strict zero-TX passive listening). Whenever you export or patch a `.terx` calibration, it writes a brand-new versioned local file (`*_copilot_vN.terx` or `*_startup_vN.terx`) with a verified IEEE 802.3 CRC-32 checksum without overwriting your original tune.
