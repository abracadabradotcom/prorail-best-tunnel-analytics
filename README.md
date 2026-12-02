# Spoortunnel Best (BETTL) Telemetry Analysis

Python and DuckDB scripts built for the ProRail Data Challenge 2026 on Spoortunnel Best (Boxtel–Eindhoven corridor). The pipeline queries ~544M rows of SCADA logbooks, 1-minute and 15-minute analog sensor series, setpoint snapshots, and RVO fault tickets out-of-core so it runs without loading full tables into RAM.

Raw ProRail datasets (`.parquet`, `.xlsx`, `.7z`) and generated outputs are excluded via `.gitignore` per challenge confidentiality rules.

## What the analysis found (post-June 8, 2026 baseline)

Following ProRail's commissioning schedule, filtering out pre-June 8 commissioning transitions removes 76 cutover events and isolates actual commercial service:

- **Tube closures (`Sluiten tunnelbuis`):** 99.98% commercial uptime. The only 3 brief closures (~27 seconds total on August 25, 2026) happened when both redundant lighting feeders (A and B) were switched off during technical-room work while trains were running (12–37 axle detections/min).
- **36-hour SLA breaches (`Herstelperiode verlopen`):** Both commercial breaches (56.6 h in September and 444.7 h in October, 501.3 h total) came from a single Priority 5 station PA ticket (`Rijwiel T.92`) that was closed administratively while the SCADA availability timer was still active.
- **Alarm noise:** 5,547 raw `Storing` events vs. 19 RVO tickets post-June 8, including a 4-second OPC UA spike across 10,000+ tags on July 8. A 5-second debounce filter would eliminate almost all non-actionable alerts.
- **Asset wear signals:**
  - *Drainage pumps (`JPA`):* Small Sump Pump 3 took 24,297 starts post-June 8 (75–142/day, +114% surge in the south cellar before an Oct 26 ticket), while Main Pumps 1 and 2 logged 0 run hours over the 88-day setpoint window.
  - *Jet fans (`JLA`):* Normal load sits on 4 fans per tube, while severe current spikes appeared on low-hour/standby units (Fan 14 hit 4,630 A vs. ~100 A nominal). 29/32 fans passed the October 1 monthly safety test.
  - *Elevator 1 (`SMC`):* Logged 519 `Niet Beschikbaar` and 375 `Verzamelstoring` alarms (~3x Lifts 2 & 3) before mid-summer remediation.
- **Energy meter scaling bug:** Cross-checking 1-minute `Vermogen` power against 88-day setpoint deltas uncovered a 100x scaling mismatch on submeters (`0.01 kWh` pulses logged as `kWh`) compared to the fiscal master meter (`~55 kW` baseline, `+116,122 kWh`), plus frozen UPS battery registers (`327,680 min / 0%`).

## Scripts (`scripts/`)

- **Coverage & verification:** `audit_all_files.py`, `audit_qna_deep_verify.py`, `verify_claims.py`, `verify_post_june8_operations.py`
- **Availability & RVO tickets:** `analisis_1_rvo_disponibilidad.py`, `deep_dive_worst_scenarios.py`, `extract_critical_tables.py`, `dump_rvo.py`, `explorar_rvo_logbook.py`
- **Pumps, fans, doors & energy:** `analisis_2_setpoints_y_bombas.py`, `analisis_2_y_3_completo.py`, `analysis_4_doors_energy_rain_en.py`, `verify_qna_alignment.py`, `verify_qna_part2.py`, `verify_qna_part3.py`, `verify_deep_qna.py`
- **Charts & PDF reports:** `generate_all_english_charts.py`, `generate_worst_scenarios_en.py`, `generate_verified_charts_07_08.py`, `generar_graficas_1.py`, `generar_graficas_2_y_3.py`, `convert_md_to_pdf.py`, `build_audit_pdf.py`

## Running locally (with authorized data)

```bash
python -m venv .venv
pip install -r requirements.txt
cp .env.example .env
```

Place the ProRail files under `opgeschoonde data/`, `niet opgeschoonde data/Setpoints/`, and `storingen (RVO's)/` (or set `PRORAIL_DATA_DIR` in `.env`), then run:

```bash
python scripts/verify_post_june8_operations.py
python scripts/generate_all_english_charts.py
python scripts/generate_verified_charts_07_08.py
```
