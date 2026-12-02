# Predictive Maintenance & SCADA Operational Intelligence — Best Railway Tunnel (`BETTL`)

> **Data Confidentiality Notice:** All raw and preprocessed ProRail datasets (`.parquet`, `.xlsx`, `.7z`), signal dictionaries, RVO maintenance logs, and generated report artifacts are excluded from this repository via `.gitignore` in accordance with ProRail Data Challenge confidentiality guidelines. Only the Python analysis pipeline, DuckDB SQL logic, and methodology are published here.

## Overview

Modern railway tunnels generate millions of automated SCADA/PLC status messages every month, yet control centers often struggle to separate benign sensor chatter from failures that genuinely threaten train safety or contractual availability.

Built for the **ProRail Data Challenge 2026** (focused on **Spoortunnel Best / `BETTL`** along the Boxtel–Eindhoven corridor), this project analyzes **544M+ telemetry, logbook, test-history, setpoint, and fault-ticket records** to shift maintenance from reactive alarm handling to predictive, risk-based asset management.

Specifically, the pipeline addresses three operational personas defined by ProRail:
- **Tunnel Inspector (Operations):** Real-time visibility into root causes of tube closures (`Sluiten tunnelbuis`), 36-hour SLA breaches (`Herstelperiode verlopen`), and alarm noise suppression.
- **Technical Tunnel Specialist (Engineering / CapEx):** Condition-based wear tracking and end-of-life replacement prioritization for pumps, tunnel jet fans, elevators, and train detection sensors.
- **Asset Information Manager (Governance & Portfolio):** Data quality auditing across energy/UPS telemetry, regulatory compliance scoring, and cross-tunnel scalability via standardized ProRail CIC naming (`=JLA`, `=JPA`, `=EKB`, `=SCA`).

---

## Tech Stack

- **Language:** Python 3
- **Analytical Engine:** [DuckDB](https://duckdb.org/) (out-of-core columnar SQL over 528M+ Parquet sensor rows without loading full tables into RAM)
- **Data Processing:** `pandas`, `numpy`, `pyarrow`, `openpyxl`
- **Visualization & Reporting:** `matplotlib`, `markdown` (headless HTML-to-PDF rendering via Edge/Chromium)

---

## Architecture & Workflow

```text
+-------------------------------------------------------------------------+
| 1. Multi-Source Data Ingestion (Local / Confidential — Excluded in Git) |
|  • Cleaned Logbook & Test History (Parquet: 12.6M+ rows)                |
|  • Analog Sensor Measurements (Parquet: 528M+ rows, 1-min & 15-min)     |
|  • Raw Late-October Exports & 3 Setpoint Snapshots (Aug 5, Aug 20, Nov1)|
|  • RVO Fault Tickets & ProRail Signal Dictionary (Excel: 45 RVOs, 16k+) |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| 2. Domain-Aware Cleaning & Out-of-Core DuckDB Pipeline                  |
|  • Deduplicate backup-PLC mirror tags (`NOT tag_dubbel` & `*` suffix)   |
|  • Enforce June 8, 2026 operational cutoff (exclude pre-cutover tests)  |
|  • Pair `komt` / `gaat` state transitions for exact episode durations   |
|  • Align 1-min & 15-min sensor resolutions; isolate scheduled test runs   |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| 3. Persona-Driven Analytics & Deliverables (`scripts/`)                 |
|  • Availability & 36h SLA forensics (`Sluiten tunnelbuis` cascades)     |
|  • Predictive wear fingerprinting (pumps, jet fans, axle counters)      |
|  • Energy submeter scaling audit & false-alarm debounce simulation      |
|  • Publication-ready Matplotlib charts & standalone HTML/PDF briefings  |
+-------------------------------------------------------------------------+
```

### Repository Structure (`scripts/`)

| Category | Key Scripts | Purpose |
|---|---|---|
| **Data Audit & Verification** | `audit_all_files.py`, `audit_qna_deep_verify.py`, `verify_claims.py`, `verify_post_june8_operations.py` | Validate full clean + raw data coverage, separate post-June 8 commercial service from commissioning, and cross-check metrics against raw Parquet/Excel exports. |
| **Availability & SLA Forensics** | `analisis_1_rvo_disponibilidad.py`, `deep_dive_worst_scenarios.py`, `extract_critical_tables.py`, `dump_rvo.py` | Reconstruct `Beschik. Indicator` episodes (`Direct herstel < 36 uur`, `Herstelperiode verlopen`, `Sluiten tunnelbuis`) and correlate SCADA alarms with RVO tickets. |
| **Asset Degradation & Auditing** | `analisis_2_setpoints_y_bombas.py`, `analisis_2_y_3_completo.py`, `analysis_4_doors_energy_rain_en.py`, `verify_qna_alignment.py`, `verify_qna_part2.py`, `verify_qna_part3.py`, `verify_deep_qna.py` | Track sump-pump start-rate surges across setpoint snapshots, jet-fan current anomalies and monthly test outcomes, train-detector fault durations, elevator faults, and energy submeter scaling discrepancies. |
| **Visualization & Reporting** | `generate_all_english_charts.py`, `generate_worst_scenarios_en.py`, `generate_verified_charts_07_08.py`, `generar_graficas_1.py`, `generar_graficas_2_y_3.py`, `convert_md_to_pdf.py`, `build_audit_pdf.py` | Generate high-resolution analytical figures and compile Markdown briefings into styled A4 PDF reports. |

---

## Key Findings & Operational Impact (Post-June 8 Commercial Baseline)

> *Methodology note:* Following the official ProRail commissioning timeline, the renewed SCADA/PLC system entered full commercial service on **June 8, 2026** (after June 6–7 track closures). Isolating post-commissioning operations separates 76 commissioning cutover transitions from true commercial risk.

1. **99.98% Commercial Uptime — Tube Closures Were Procedural, Not Random Hardware Failures:**
   - Only **3 brief `Sluiten tunnelbuis` episodes (~27 seconds total)** occurred in commercial service (August 25, 2026), triggered when redundant lighting feeders A and B were simultaneously de-energized during technical-room work while trains were running (12–37 axle detections/min).
   - **Recommendation:** Enforce a software/procedural make-before-break interlock on low-voltage lighting distributors (`HKL400`/`HKL690`) to prevent dual-feeder isolation in `Bedrijf` mode.

2. **100% of 36-Hour SLA Breaches (`Herstelperiode verlopen`, 501.3 h) Traced to Ticket Governance:**
   - Both commercial breaches (56.6 h in late September and 444.7 h in October) stemmed from a single non-urgent (**RVO Priority 5**) station public-address fault (`Rijwiel T.92`), where administrative ticket closure occurred despite the underlying SCADA safety timer remaining active.
   - **Recommendation:** Synchronize SCADA availability timers with RVO closure rules (block ticket closure while the physical tag remains `Niet Beschikbaar`) and trigger automated 24-hour pre-SLA escalation alerts.

3. **>99.6% Alarm-to-Ticket Noise Ratio (Reducing Dispatch Fatigue):**
   - Post-June 8, the logbook recorded **5,547 raw `Storing` events** versus **19 official RVO tickets**, including a 4-second OPC UA transient storm across 10,000+ tags on July 8 with zero physical failure.
   - **Recommendation:** Apply a **5-second persistence debounce filter** before operator alerting to prevent unnecessary technician callouts.

4. **Predictive Asset Degradation & Condition-Based CapEx:**
   - **Drainage Pumps (`JPA`):** Small Sump Pump 3 absorbed **24,297 starts** post-June 8 (75–142 starts/day, surging **+114%** in the south cellar prior to an October 26 RVO ticket), while heavy-duty Main Pumps 1 and 2 logged **0 run hours** over the 88-day setpoint window. Automated PLC duty rotation prevents pump 3 thermal fatigue and main-pump mechanical seizure.
   - **Tunnel Jet Fans (`JLA`):** Normal load concentrates on 4 fans per tube, while severe electrical/control faults appeared on standby/low-hour fans (e.g., Fan 14 commercial current spikes reaching **4,630 A** vs. ~100 A nominal). In the October 1 automated monthly safety test, **29/32 fans (90.6%)** passed, providing audit-ready evidence for phased replacement.
   - **Elevator 1 (`SMC`):** Logged **519 `Niet Beschikbaar`** and **375 `Verzamelstoring`** alarms post-June 8 (~3× higher than Lifts 2 & 3) prior to mid-summer remediation and setpoint counter reset.

5. **Data Quality & Portfolio Telemetry Audit:**
   - Cross-integrating 1-minute active power (`Vermogen`) against 88-day setpoint deltas revealed a **100× scaling discrepancy** on individual energy submeters (`0.01 kWh` pulses logged as kWh) relative to the fiscal master meter (`~55 kW` baseline, `+116,122 kWh`), alongside frozen UPS battery capacity registers (`327,680 min / 0%`). Standardizing conversion factors is essential before scaling energy KPIs across the national tunnel portfolio.

---

## Local Setup (With Authorized Data)

1. **Clone the repository and install dependencies:**
   ```bash
   git clone <your-repo-url>
   cd prorail-best-tunnel-analytics
   python -m venv .venv
   # Activate virtual environment (Windows PowerShell: .venv\Scripts\Activate.ps1 | Linux/macOS: source .venv/bin/activate)
   pip install -r requirements.txt
   ```

2. **Configure optional environment variables:**
   ```bash
   cp .env.example .env
   ```
   Set `PRORAIL_DATA_DIR` if your authorized ProRail datasets are stored outside the repository root, and `EDGE_PATH` / `ARTIFACTS_DIR` only if rendering PDFs or copying figures to an external directory.

3. **Place authorized ProRail data in the expected layout:**
   - `opgeschoonde data/logboek/bedrijfsvoering_plus.parquet`
   - `opgeschoonde data/meetwaarden/meetwaarden_2026-*.parquet`
   - `niet opgeschoonde data/Setpoints/*.parquet`
   - `storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx`

4. **Run verification and visualization scripts from the project root:**
   ```bash
   python scripts/verify_post_june8_operations.py
   python scripts/generate_all_english_charts.py
   python scripts/generate_verified_charts_07_08.py
   ```
