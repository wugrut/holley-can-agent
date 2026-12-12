# Holley EFI Intelligence Copilot
### Agentic AI Calibration, Live Telemetry & Diagnostics Studio for Holley Terminator X / X MAX
*Universal companion for any Holley Terminator X or Terminator X MAX build — NA, Turbo, Supercharged, Pump Gas, or Flex-Fuel / E85*

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Frontend: React + TypeScript](https://img.shields.io/badge/UI-React_%2B_TypeScript-61DAFB.svg)](https://react.dev/)
[![Google GenAI: Gemini 4](https://img.shields.io/badge/AI-Google_Gemini_4-4285F4.svg)](https://aistudio.google.com/)
[![Executable: Standalone .EXE](https://img.shields.io/badge/Windows-Native_Desktop_.EXE-00e676.svg)]()
[![Tests: 154 Passing](https://img.shields.io/badge/Tests-154%2F154_Passing-brightgreen.svg)]()

---

## ⚡ BLUF (Bottom Line Up Front)

**Holley EFI Intelligence Copilot** is a high-performance calibration and telemetry companion that combines a **Customizable Live Digital HUD**, a Terminator X-aligned **16×16 Fuel VE & Spark/Knock Studio**, and an expert tuning assistant powered by **Google Gemini 4**.

1. **Native Desktop Standalone Executable (`Holley_EFI_Copilot.exe`)**:
   - Zero installation, zero Python/Node required on your tuning laptop.
   - Double-click **`Holley_EFI_Copilot.exe`** to open a dedicated dark-themed Windows Edge WebView2 desktop window (`pywebview`) with clean server shutdown on window close (use `--browser` for a browser tab or `--no-browser` for headless mode).
   - **Clean-Slate Startup**: Starts cleanly without preloading old/test datalogs or simulator data by default (pass `--preload-latest` to preload the newest log on disk, or `--interface simulator` for offline demos).
2. **Two Clean, Dedicated Workspaces (Vite + React + TypeScript)**:
   - **`⚡ Live Dash`**: High-contrast, full-screen digital instrument cluster with 4 presets (*Drag Strip*, *Street Cruiser*, *Dyno / Tuning*, *Sensor Health*) + saved *Custom* layout, 4 gauge styles (Radial Dial, Linear Bar, Digital Stat Box, Rolling Sparkline), and real-time hardware circuit fault badges.
   - **`🎯 Tuning Studio`**: Dual-panel Gemini 4 Calibration Copilot + **`[⛽ Fuel VE | ⚡ Spark & Knock]`** 16×16 table studio with:
     - **Real-Time Live Cell Tracer**: Cyan glow on the active `RPM × MAP kPa` cell + 4-cell interpolation bracket while streaming live CAN.
     - **Multi-Cell Region Selection**: Click-and-drag or `Shift+Click` any rectangular block of cells and click **`✨ Ask Gemini About N Cells`** for zone-level trend and smoothness analysis.
     - **4-Cell Bilinear VE Attribution**: Matches Terminator X ECU interpolation across straddling cells with `-3.0 PSI` fuel-pressure sag interlock and MAT/high-IAT (`> 165°F`) rejection.
     - **Opt-In Add-Only Boost Safety Extrapolation**: Carries strictly positive (`+fuel`) trims upward into unvisited boost rows (`> 105 kPa`) so unexpected boost spikes land rich, never lean.
     - **WOT Multi-Trace Pull Chart & Pull-to-Pull Deltas**: Visualizes RPM, Boost, Measured vs. Target AFR, and 58 PSI Rail Differential after every pass, plus Bank 1 vs. Bank 2 wideband imbalance alerts.
3. **Automatic WinUSB Handoff & Zero-Touch Datalog Ingestion**:
   - Automatically **yields** the Holley USB-CAN cable when `Terminator X.exe` opens and **reclaims** live CAN streaming after it closes.
   - Monitors `Documents\Holley\Terminator X V3\Data Logs\`, Google Drive, and handheld SD cards with NumPy-accelerated `.dlz` decompression and LRU caching.
4. **Direct `.terx` Tune File Saving & 1-Click `Ctrl+V`**:
   - Save corrections directly into a new versioned `.terx` calibration file (`*_copilot_vN.terx`) with automatic IEEE 802.3 CRC-32 recalculation, or copy the 16×16 Base VE table for `Ctrl+V` paste into Holley software.
5. **Persistent Connection Diagnostics**:
   - Automatically logs USB-CAN handshakes, WinUSB handle locks, and telemetry frame rates to `logs/holley_copilot.log` (mirrored to `G:\My Drive\Holley\logs\`).
   - One-click **`🩺`** button in the header copies a complete hardware diagnostic snapshot straight to your clipboard.

---

## 🖥️ Studio Architecture: Two Dedicated Modes

```
╔════════════════════════════════════════════════════════════════════════════════════════╗
║ ⚡ HOLLEY EFI COPILOT   Terminator X / X MAX Studio     [⚡ Live Dash] [🎯 Tuning Studio] 🩺 ║
╚════════════════════════════════════════════════════════════════════════════════════════╝

MODE 1: ⚡ LIVE DIGITAL HUD (Cockpit & Trackside Instrumentation)
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ PRESETS: [🏁 Drag Strip] [🚗 Street Cruiser] [🎯 Dyno / Tuning] [🩺 Sensor Health]    │
├─────────────────────┬─────────────────────┬─────────────────────┬──────────────────────┤
│    ENGINE RPM       │    BOOST PRESSURE   │  FUEL RAIL PRESSURE │  WIDEBAND AFR (AVG)  │
│   [ 6,240 RPM ]     │     [ 14.8 PSI ]    │   [ 72.8 PSI ]      │     [ 11.4 AFR ]     │
│   (Radial Dial)     │    (Radial Dial)    │    (Linear Bar)     │     (Linear Bar)     │
├─────────────────────┼─────────────────────┼─────────────────────┼──────────────────────┤
│  TRANSBRAKE STATUS  │  4L80E INPUT RPM    │ KNOCK RETARD TRACE  │  COOLANT / TRANS     │
│     [ LOCKED ]      │    [ 3,180 RPM ]    │   [ 0.0° Retard ]   │   192°F  │  185°F    │
│     (Stat Box)      │     (Stat Box)      │  (Sparkline Chart)  │      (Stat Box)      │
└─────────────────────┴─────────────────────┴─────────────────────┴──────────────────────┘

MODE 2: 🎯 TUNING STUDIO (Dual-Panel Calibration & VE Optimizer)
┌───────────────────────────────────────────┬────────────────────────────────────────────┐
│   🤖 AI CALIBRATION CO-DRIVER (LEFT)      │   🎯 16×16 FUEL VE OPTIMIZER (RIGHT)       │
│                                           │                                            │
│   📥 Drag & Drop Holley .dl/.dlz Log Here │   Tune: [Default Turbo LS ▼]  Revisions (3)│
│                                           │   [x] Fold Fuel Learn % into Base VE       │
│   [⛽ 1:1 Fuel PSI]  [📈 WOT & AFR Safety] │                                            │
│   [🎯 16x16 VE Map]  [🔍 Idle Stability]   │   🏁 POST-PULL VERDICT:                    │
│   [🏎️ Staging]       [⚙️ 4L80E Converter]  │   Peak 14.8 PSI @ 6,240 RPM • AFR 11.4     │
│                                           │   58.0 PSI Effective Rail Delta (Verified) │
│   💬 Gemini Conversational Feed:          │                                            │
│   "Your 2nd gear pull maintained 58.0 PSI │   ┌─────┬──────┬──────┬──────┬──────┐      │
│    differential across 14.8 PSI boost.    │   │ RPM │ 20k  │ 100k │ 180k │ 260k │      │
│    Rail pressure peaked at 72.8 PSI. VE   │   ├─────┼──────┼──────┼──────┼──────┤      │
│    cells between 5000-5600 RPM / 180 kPa  │   │ 5200│  58  │  84  │ 112+4│ 128  │      │
│    require a +3.2% trim for 11.5 target." │   │ 5600│  61  │  88  │ 118+3│ 134  │      │
│                                           │   └─────┴──────┴──────┴──────┴──────┘      │
│   [Ask Gemini anything about your tune...]│   [💾 Save to .terx]  [📋 Copy 16x16 VE]   │
└───────────────────────────────────────────┴────────────────────────────────────────────┘
```

---

## 🏎️ Vehicle Profile Configuration (`config.yaml`)

Holley EFI Intelligence Copilot works out of the box with **any** Holley Terminator X / X MAX vehicle. All safety thresholds, fuel pressure targets, gear/tire physics, and Gemini AI context are driven by the `vehicle:` section in [`config.yaml`](config.yaml):

- **Fuel System**: Base rail pressure (e.g., `43.5 PSI` or `58.0 PSI` 1:1 boost-referenced), injector sizing, gasoline AFR or Lambda / Flex-Fuel E85.
- **Engine & Induction**: Naturally aspirated, turbo, or supercharged; configurable RPM redline, coolant learning floor (`min_coolant_f`), and boost limits (pump gas vs. E85).
- **Drivetrain**: Manual or electronic automatic (e.g., 4L80E / 4L60E) gear ratios, final drive ratio, and tire diameter for converter slip and speed calculations.
- **Calibration Axes**: Automatically adopts the exact 16×16 MAP & RPM breakpoints from whatever `.terx` file you load.

<details>
<summary><strong>Example Build Profile (Included Reference Config: 1980 Ford Fairmont Turbo 4.8L LS)</strong></summary>

The repository ships with a complete reference profile calibrated for a **1980 Ford Fairmont 4-Door "Boxtop" Turbo 4.8L LS + 4L80E** as a working example of how detailed you can make `config.yaml`:

| Subsystem | Example Parameter | Diagnostic Rule |
|:---|:---|:---|
| **Vehicle** | 1980 Ford Fairmont 4-Door "Boxtop" (Fox body) | ~3,300 lbs race weight |
| **Engine & Cam** | GM 4.8L LS (`LM7`/`LR4`), Elgin E-1840-P Sloppy Stage 2 | Low idle vacuum (~45–55 kPa) |
| **Turbocharger** | VS Racing 78/75 + 3" FMIC | Standard 12–15 PSI; 17 PSI pump cut; 20 PSI E85 max |
| **Fuel System** | Racetronix 420 LPH + 58 PSI 1:1 boost-ref + Deka 80s + Flex Fuel | `P_fuel - P_boost ≈ 58.0 PSI` |
| **Transmission** | GM 4L80E + Yank 3600 stall + 3rd-gear transbrake | Slip ratio audit + 3000–3200 RPM staging filter |
| **Rear Axle** | Ford 8.8 (`3.73:1`), 245/45R17 (`25.85"` tire) | Used for turbine speed / converter slip math |

</details>

---

## 🤖 Gemini 4 Agentic Capabilities

The AI layer uses Google's official `google-genai` SDK targeting **Gemini 4 Hydrogen** (`gemini-4-hydrogen`, default) with live model switching in the Studio UI between **Gemini 4 Hydrogen**, **Gemini 4 Neon** (`gemini-4-neon`), **Gemini 4 Carbon** (`gemini-4-carbon`), and **Gemini 3.8 Flash** (`gemini-3.8-flash`).

Rather than hallucinating or guessing numbers, Gemini calls **grounded, deterministic Python tools** behind the scenes:

### 1. `audit_fuel_system()` — 1:1 Boost Reference Tracking
- **The Rule:** The fuel pressure regulator must increase mechanical rail pressure by exactly 1 PSI for every 1 PSI of manifold boost.
- **The Check:**
  $$\text{Effective Rail Differential} = P_{\text{fuel}} - P_{\text{boost}} \approx 58.0\text{ PSI}$$
- At 0 PSI boost (101 kPa), rail pressure should be ~58 PSI. At 14 PSI boost, rail pressure must rise to ~72 PSI (72 - 14 = 58 PSI differential).
- If effective pressure drops below 53 PSI, Gemini immediately warns of fuel pump cavitation, voltage sags, or disconnected boost-reference vacuum lines.

### 2. `get_ve_recommendations(include_learn=True)` — 16×16 Table Optimizer
- Calculates cell-by-cell VE corrections across a 16×16 RPM (`500..7000`) × MAP (`20..260 kPa`) matrix.
- **Transient Filtering:** Excludes samples with $|d\text{TPS}/dt| > 25\%/\text{s}$ or $|d\text{MAP}/dt| > 65\text{ kPa/s}$.
- **Temperature Gating:** Excludes cold engine samples ($\text{ECT} < 160^\circ\text{F}$) and DFCO intervals.
- **Learn Table Folding:** When enabled, folds both Holley ECU Learn % and Closed-Loop Compensation into the recommended Base VE table:
  $$\text{Recommended\_VE} = \text{Base\_VE} \times \left(1 + \frac{\text{CL\_Comp} + \text{Fuel\_Learn}}{100}\right)$$

### 3. `analyze_datalog(file_path)` — Native Binary Decompressor
- Pure Python reverse-engineered decompressor and parser for Holley `.dl` and `.dlz` files (Terminator X V3 2512-byte layout and Holley V6 4120-byte layout).
- Extracts WOT pulls, peak boost, wideband AFR error against target AFR, minimum rail pressure, max injector duty cycle, and knock retard events.

### 4. `audit_drivetrain_and_staging()` — Transmission Slip & Launch Staging
- Audits automatic transmission gear progression and torque converter slip ratio across WOT shifts using the axle ratio, tire diameter, and gear ratios configured in `config.yaml`.
- Detects launch / 2-step / transbrake staging intervals and excludes them from steady-state VE learning.

---

## 📂 Zero-Touch File Monitoring (How It Works on Your Laptop)

The application includes an active background file watcher (`AutoHandoffWatcher`) that dynamically monitors:

- `%USERPROFILE%\Documents\Holley\Terminator X V3\Data Logs\`
- `%USERPROFILE%\OneDrive\Documents\Holley\Terminator X V3\Data Logs\`
- `%USERPROFILE%\Documents\Holley\Terminator X V3\Global Files\`
- Current execution directory (`G:\My Drive\Holley` or local folder)
- Any connected SD card or USB flash drive containing a `Holley` folder

### The Auto-Pilot Loop:
1. Make a pass or dyno pull.
2. In Holley software, click "Stop Datalog" (saving the file).
3. The Copilot detects the file modification in **~1.5 seconds**.
4. It parses the run, updates the 16×16 heatmap table, writes `COPY 16x16 VE TABLE (CTRL+V).txt` to your drive, and Gemini posts an engineering summary to the studio chat with audio announcement.
5. You click in the Holley Base Fuel table and hit `Ctrl+V`.

---

## 🚀 Quickstart: Running on Your Tuning Laptop

### Option 1: Standalone Single Executable (No Python or Node Required)
1. On your tuning laptop, open **`G:\My Drive\Holley`** (or extract the portable zip).
2. Double-click:
   ```cmd
   Holley_EFI_Copilot.exe
   ```
3. The native desktop window opens automatically (still accessible from a phone/tablet on WiFi at `http://<laptop-ip>:8420`).
4. *(Optional)* Click **🔑** in the header and paste your Google Gemini API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey). (If left blank, the app runs on its built-in offline EFI expert engine).

### Option 2: Running from Source (Python + Vite/React Frontend)
```bash
# Clone the repository
git clone https://github.com/wugrut/holley-can-agent.git
cd holley-can-agent

# Install Python dependencies
pip install -r requirements.txt

# Run the native desktop studio (clean slate, Holley WinUSB default)
python portable_entry.py dashboard --port 8420

# Optional flags:
#   --interface simulator   # Stream virtual ECU demo data
#   --browser               # Open in default web browser instead of native window
#   --no-browser            # Headless server mode (e.g. Linux / EVO-X2)
#   --preload-latest        # Preload newest .dl/.dlz on disk at startup

# Frontend development (hot-reload Vite dev server proxying /api and /ws -> :8420)
cd frontend && npm install && npm run dev
# Build production UI bundle into holley_can/static/
npm run build
```

---

## 🧪 Automated Test Suite

The test suite covers binary parsing, VE matrix math, Gemini tool dispatch, 1:1 boost reference audits, and safety invariants:

```bash
pytest -v
```

```text
============================= test session starts =============================
154 passed in 5.47s
```

---

## 📄 Documentation Directory

- [`docs/AI_ARCHITECTURE.md`](docs/AI_ARCHITECTURE.md) — Grounded LLM reasoning layer, tool calling schemas, and safety isolation.
- [`docs/HOLLEY_CAN_PROTOCOL_REVERSED.md`](docs/HOLLEY_CAN_PROTOCOL_REVERSED.md) — Complete reverse-engineered 29-bit CAN arbitration, RPC multi-frame streaming, and hardware circuit fault bitfield specification.
- [`docs/CAN_PROTOCOL.md`](docs/CAN_PROTOCOL.md) — Holley standard HEFI & Racepak 1 Mbps CAN channel specifications.
- [`docs/HOLLEY_USB_CAN_INTERFACE.md`](docs/HOLLEY_USB_CAN_INTERFACE.md) — WinUSB driver reverse-engineering for Holley 558-443 cable.
- [`FIELD_GUIDE.md`](FIELD_GUIDE.md) — Trackside tuning and hardware wiring field manual.

---

## ⚖️ License & Passive Safety Invariant

Distributed under the MIT License.

**Read-Only Calibration Safety Invariant:** Holley EFI Intelligence Copilot **never** flashes ECU EEPROM or modifies live ECU tables. Over the Holley 558-443 USB-CAN cable, it passively listens to `0x1E...` HEFI/Racepak broadcasts and—when broadcasts are absent—performs read-only Bus-1 RPC monitor polling (`cmd 0x44`, disableable via `HOLLEY_AUTO_MONITOR_POLL=0` for strict zero-TX passive listening). When you explicitly export a `.terx` calibration, it writes a new versioned local file (`*_copilot_vN.terx`) with a verified CRC-32 checksum without overwriting your original tune.
