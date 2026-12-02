import os
import duckdb
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import shutil
from pathlib import Path

BASE = Path(os.getenv("PRORAIL_DATA_DIR", Path(__file__).resolve().parent.parent))
LOG_PATH = str(BASE / "opgeschoonde data" / "logboek" / "bedrijfsvoering_plus.parquet")
OUT_DIR = BASE / "outputs"
ART_DIR = Path(os.getenv("ARTIFACTS_DIR")) if os.getenv("ARTIFACTS_DIR") else None

con = duckdb.connect()

print("=== 1. EXTRACTING TRAIN NUMBERS & CONTEXT AROUND DAYTIME STANDSTILLS & AUG 25 SLUITEN TUNNELBUIS ===")
windows = [
    ("Aug 25 Sluiten Tunnelbuis (Lighting A+B loss)", "2026-08-25 09:24:00", "2026-08-25 09:56:00"),
    ("Jun 09 19:19 Treinstilstand OA (Track DB)", "2026-06-09 19:15:00", "2026-06-09 19:25:00"),
    ("Jun 18 20:54 Treinstilstand OA (Track DB)", "2026-06-18 20:50:00", "2026-06-18 21:00:00"),
    ("Jun 23 08:29 Rush-Hour Treinstilstand OA (Track AB)", "2026-06-23 08:25:00", "2026-06-23 08:35:00"),
    ("Jul 08 21:13 UPS-A / RIO Switch Storm & Treinstilstand OA", "2026-07-08 21:10:00", "2026-07-08 21:20:00"),
    ("Jul 15 20:01 Grid Outage Kast 16 (RVO #81120652)", "2026-07-15 19:58:00", "2026-07-15 20:20:00"),
    ("Jul 29 14:19 Daytime Treinstilstand OA (Track DB)", "2026-07-29 14:15:00", "2026-07-29 14:25:00"),
    ("Sep 29 16:34 & 18:51 Rush-Hour Treinstilstand (Track AB)", "2026-09-29 16:30:00", "2026-09-29 18:56:00"),
]

for label, t0, t1 in windows:
    df_w = con.execute(f"""
        SELECT
            CAST(tijd_lokaal AS VARCHAR) AS local_time,
            zone,
            object,
            melding,
            klasse,
            richting
        FROM '{LOG_PATH}'
        WHERE NOT tag_dubbel
          AND tijd_lokaal BETWEEN '{t0}' AND '{t1}'
          AND (
              melding ILIKE '%Treinnummer%'
              OR melding ILIKE '%Treinstilstand%'
              OR melding ILIKE '%TSD voorAlarm%'
              OR melding ILIKE '%Sluiten%'
              OR melding ILIKE '%Direct herstel%'
              OR melding ILIKE '%Sein Rood%'
          )
        ORDER BY tijd_lokaal ASC
    """).df()
    trains = df_w[df_w['melding'].str.contains('Treinnummer', case=False, na=False)][['local_time', 'zone', 'object', 'melding']].drop_duplicates(subset=['zone', 'object', 'melding'])
    tsd_alarms = df_w[df_w['melding'].str.contains('Treinstilstand|TSD voorAlarm|Sluiten', case=False, na=False)]
    print(f"\n--- {label} ({t0} to {t1}) ---")
    if len(trains) > 0:
        print("Active Train Numbers:")
        print(trains.head(12).to_string(index=False))
    if len(tsd_alarms) > 0:
        print("Alarms / Tube Closure Events:")
        print(tsd_alarms[['local_time', 'zone', 'object', 'melding', 'klasse', 'richting']].head(20).to_string(index=False))

# Count sectie bezet transitions during Aug 25 09:20-10:00 to see how many trains traversed the tunnel while lighting was failing
df_aug25_sec = con.execute(f"""
    SELECT
        strftime(tijd_lokaal, '%Y-%m-%d %H:%M:00') AS min_local,
        zone,
        COUNT(*) FILTER (WHERE melding = 'Sectie bezet' AND lower(richting) = 'komt') AS sectie_bezet_komt,
        COUNT(*) FILTER (WHERE melding = 'Trein gedetecteerd' AND lower(richting) = 'komt') AS trein_det_komt
    FROM '{LOG_PATH}'
    WHERE NOT tag_dubbel
      AND tijd_lokaal BETWEEN '2026-08-25 09:15:00' AND '2026-08-25 10:05:00'
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df()
print("\nAug 25 Minute-by-Minute Train Activity during Sluiten Tunnelbuis:")
print(df_aug25_sec[df_aug25_sec['sectie_bezet_komt'] + df_aug25_sec['trein_det_komt'] > 0].to_string(index=False))

# ==============================================================================
# CHART 07: WORST-CASE AVAILABILITY SCENARIOS (SLUITEN TUNNELBUIS & 36H CLIFF)
# ==============================================================================
plt.rcParams['font.sans-serif'] = 'Segoe UI'
plt.rcParams['axes.edgecolor'] = '#CBD5E1'
plt.rcParams['axes.linewidth'] = 0.8

fig = plt.figure(figsize=(16, 10.5), dpi=180)
fig.patch.set_facecolor('#F8FAFC')
gs = fig.add_gridspec(2, 2, height_ratios=[1.05, 1.15], width_ratios=[1.15, 1.0], hspace=0.36, wspace=0.25)

# Panel A (Top Left): The 36-Hour Repair SLA Cliff - Top Post-Commissioning Countdowns vs 36h Limit
ax1 = fig.add_subplot(gs[0, 0])
ax1.set_facecolor('#FFFFFF')

episodes_36h = [
    ("Oct 02–Oct 22: Rijwiel PA/Evac Alarm\n(RVO #81125956 closed 'Geen onderzoek'!)", 36.0, 444.7, "#DC2626", "BREACHED 36h SLA (+444.7h Expired)"),
    ("Sep 26–Sep 30: Rijwiel PA/Evac Alarm\n(RVO #81125684 opened 71h late!)", 36.0, 56.6, "#DC2626", "BREACHED 36h SLA (+56.6h Expired)"),
    ("Jul 15–Jul 16: Grid Outage Kast 16 + Fans\n(RVO #81120652 + Onvold. Vent. Beschik.)", 18.43, 0.0, "#F59E0B", "18.4h / 36h (51% of SLA used)"),
    ("Aug 04: Rijwiel PA/Evac Alarm\n(Early warning 7 wks before Sep breach)", 7.85, 0.0, "#F59E0B", "7.9h / 36h (22% of SLA used)"),
    ("Aug 23: Planned Night Maintenance\n(690V Trafo Replacement — RVO #81120728)", 2.38, 0.0, "#3B82F6", "2.4h / 36h (7% of SLA used)"),
    ("Aug 09: Track DB Axle Counter 12 Fault\n(Disabled Train Standstill Detection DB)", 2.00, 0.0, "#3B82F6", "2.0h / 36h (6% of SLA used)"),
    ("Jul 16 (Noon): Fire Pump 2 Pressure Fault\n(TR-3O Blusleiding Niet Beschikbaar)", 1.71, 0.0, "#3B82F6", "1.7h / 36h (5% of SLA used)"),
    ("Aug 11: Fire Alarm Panel (BMC)\n(Rijwiel Brandmeldcentrale Niet Beschikbaar)", 0.50, 0.0, "#64748B", "0.5h / 36h (1.4% of SLA used)"),
]
episodes_36h.reverse()

y_pos = np.arange(len(episodes_36h))
countdown_hrs = [x[1] for x in episodes_36h]
expired_hrs = [x[2] for x in episodes_36h]
colors_36h = [x[3] for x in episodes_36h]

ax1.barh(y_pos, countdown_hrs, color=colors_36h, height=0.62, alpha=0.9, label='Time in Direct herstel < 36 uur (h)')
ax1.axvline(36.0, color='#991B1B', linestyle='--', linewidth=2.2, label='36-Hour SLA Cliff (Herstelperiode verlopen)')

for i, (label, ch, eh, col, note) in enumerate(episodes_36h):
    ax1.text(min(ch, 35.5) + 0.8, i, note, va='center', ha='left', fontsize=8.5, fontweight='bold',
             color='#991B1B' if eh > 0 else '#1E293B')

ax1.set_yticks(y_pos)
ax1.set_yticklabels([x[0] for x in episodes_36h], fontsize=8.5, fontweight='bold', color='#1E293B')
ax1.set_xlim(0, 58)
ax1.set_xlabel("Hours in 'Direct herstel < 36 uur' Countdown (Post-Commissioning)", fontsize=9.5, fontweight='bold', color='#334155')
ax1.set_title("A. Post-Commissioning 'Direct herstel < 36 uur' Countdowns vs. 36h Cliff", fontsize=11, fontweight='bold', color='#0F172A', pad=10)
ax1.grid(axis='x', linestyle=':', alpha=0.6)
ax1.legend(loc='lower right', fontsize=8, framealpha=0.95)

# Panel B (Top Right): Anatomy of all 79 'Sluiten tunnelbuis' Episodes (Commissioning vs Normal Operation)
ax2 = fig.add_subplot(gs[0, 1])
ax2.set_facecolor('#FFFFFF')

categories = [
    "Jun 02–03:\nPSI Cutover\n(20.9h / 17.4h)",
    "Jun 04:\nPSI Test\n(3x 3.81h)",
    "Jun 03–07:\nOther Tests\n(69 ep <1.2h)",
    "Aug 25 (Live):\nLighting A+B\n(3 ep: 15s,5s,7s)"
]
ep_counts = [4, 3, 69, 3]
tot_hours = [39.13, 11.43, 8.21, 0.0075]
bar_cols = ['#64748B', '#94A3B8', '#CBD5E1', '#DC2626']

x_idx = np.arange(len(categories))
ax2.bar(x_idx, tot_hours, color=bar_cols, width=0.52, edgecolor='#1E293B', linewidth=0.8)
ax2.set_ylabel("Total Duration in 'Sluiten tunnelbuis' (Hours)", fontsize=9.5, fontweight='bold', color='#334155')
ax2.set_xticks(x_idx)
ax2.set_xticklabels(categories, fontsize=8.3, fontweight='bold', color='#1E293B')
ax2.set_ylim(0, 47)
ax2.set_title("B. All 79 'Sluiten tunnelbuis' Episodes: PSI Cutover vs. Live Operation", fontsize=11, fontweight='bold', color='#0F172A', pad=10)
ax2.grid(axis='y', linestyle=':', alpha=0.6)

for i, (cnt, hrs) in enumerate(zip(ep_counts, tot_hours)):
    if i < 3:
        ax2.text(i, hrs + 1.0, f"{hrs:.1f} h\n({cnt} episodes)\n[Commissioning]", ha='center', va='bottom', fontsize=8.3, fontweight='bold', color='#334155')
    else:
        ax2.annotate(f"ONLY Post-Commissioning\nTube Closure Orders!\n3 episodes (27 sec total)\nduring live morning traffic!",
                     xy=(i, 0.5), xytext=(i - 0.55, 23),
                     arrowprops=dict(facecolor='#DC2626', shrink=0.08, width=2, headwidth=7),
                     ha='center', va='center', fontsize=8.6, fontweight='bold', color='#991B1B',
                     bbox=dict(boxstyle='round,pad=0.4', facecolor='#FEF2F2', edgecolor='#DC2626', lw=1.5))

# Panel C (Bottom Full Width): Second-by-Second Forensic Timeline of the Aug 25, 2026 'Sluiten tunnelbuis' Incident
ax3 = fig.add_subplot(gs[1, :])
ax3.set_facecolor('#FFFFFF')

ax3.set_ylim(-0.6, 4.8)
ax3.set_xlim(0, 32) # 09:24 to 09:56 (32 minutes)

sluiten_windows = [
    (2 + 17/60, 2 + 32/60, "09:26:17–09:26:32 (15s)\nBuis-2O SLUITEN TUNNELBUIS"),
    (15 + 26/60, 15 + 31/60, "09:39:26–09:39:31 (5s)\nBuis-2O SLUITEN TUNNELBUIS"),
    (29 + 59/60, 30 + 6/60, "09:53:59–09:54:06 (7s)\nBuis-1W SLUITEN TUNNELBUIS"),
]
for s0, s1, slabel in sluiten_windows:
    ax3.axvspan(s0 - 0.12, s1 + 0.12, color='#FEE2E2', alpha=0.95, zorder=1)
    ax3.axvline(s0, color='#DC2626', linestyle='-', linewidth=2.0, zorder=3)

# Lane 4: Doors open (Technician inside TR-2O / TR-2W / Vluchtdeuren)
ax3.broken_barh([(0, 32)], (3.75, 0.5), facecolors='#E0E7FF', edgecolors='#4F46E5', linewidth=1.2, zorder=2)
ax3.text(16, 4.0, "TECHNICIAN ON SITE: TR-2O, TR-2W & Escape Doors 2/3 'Open (bedrijf)' (Manual Breaker Switching)",
         ha='center', va='center', fontsize=8.8, fontweight='bold', color='#312E81', zorder=4)

# Lane 3: Lighting Group B (K1-B..K6-B) power off windows
group_b_bars = [
    (2 + 11/60, 21/60),   # 09:26:11 - 09:26:32 (Buis-2O K1B-K6B)
    (15 + 22/60, 17/60),  # 09:39:22 - 09:39:39 (Buis-2O K1B-K6B)
    (29 + 16/60, 9/60),   # 09:53:16 - 09:53:25 (Buis-1W K1B-K3B)
    (29 + 34/60, 6/60),   # 09:53:34 - 09:53:40 (Buis-1W K4B-K6B)
    (29 + 57/60, 10/60),  # 09:53:57 - 09:54:07 (Buis-1W K1B-K6B)
]
ax3.broken_barh(group_b_bars, (2.75, 0.5), facecolors='#FDE68A', edgecolors='#D97706', linewidth=1.2, zorder=2)
ax3.text(8.5, 3.0, "Lighting Feed Group B (K1-B..K6-B) 'Storing voeding'", ha='center', va='center', fontsize=8.5, fontweight='bold', color='#92400E')

# Lane 2: Lighting Group A (K1-A..K6-A) power off windows
group_a_bars = [
    (2 + 16/60, 21/60),   # 09:26:16 - 09:26:37 (Buis-2O K1A-K6A)
    (14 + 34/60, 12/60),  # 09:38:34 - 09:38:46 (Buis-2O K1A-K3A)
    (14 + 52/60, 10/60),  # 09:38:52 - 09:39:02 (Buis-2O K4A-K6A)
    (15 + 23/60, 8/60),   # 09:39:23 - 09:39:31 (Buis-2O K1A-K6A)
    (28 + 38/60, 11/60),  # 09:52:38 - 09:52:49 (Buis-1W K1A-K3A)
    (28 + 58/60, 5/60),   # 09:52:58 - 09:53:03 (Buis-1W K4A-K6A)
    (29 + 55/60, 15/60),  # 09:53:55 - 09:54:10 (Buis-1W K1A-K6A)
]
ax3.broken_barh(group_a_bars, (1.75, 0.5), facecolors='#FDBA74', edgecolors='#EA580C', linewidth=1.2, zorder=2)
ax3.text(8.5, 2.0, "Lighting Feed Group A (K1-A..K6-A) 'Storing voeding'", ha='center', va='center', fontsize=8.5, fontweight='bold', color='#9A3412')

# Lane 1: Beschik. Indicator State
ax3.broken_barh([(0, 32)], (0.75, 0.5), facecolors='#DCFCE7', edgecolors='#16A34A', linewidth=1.0, zorder=2)
ax3.broken_barh([(s0 - 0.08, (s1 - s0) + 0.16) for s0, s1, _ in sluiten_windows], (0.75, 0.5), facecolors='#DC2626', edgecolors='#7F1D1D', linewidth=1.5, zorder=4)
for s0, s1, slabel in sluiten_windows:
    ax3.text((s0 + s1)/2, 1.38, slabel, ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#991B1B',
             bbox=dict(boxstyle='round,pad=0.25', facecolor='#FEF2F2', edgecolor='#DC2626', lw=1.0), zorder=5)

# Lane 0: Train passages (Sectie bezet / Trein gedetecteerd) every minute from df_aug25_sec
for _, row in df_aug25_sec.iterrows():
    t_min = (pd.Timestamp(row['min_local']) - pd.Timestamp('2026-08-25 09:24:00')).total_seconds() / 60.0
    if 0 <= t_min <= 32 and (row['sectie_bezet_komt'] + row['trein_det_komt'] > 0):
        ax3.scatter(t_min, 0.0, s=55, color='#1D4ED8', marker='>', zorder=5)

ax3.text(16, -0.38, "Blue Markers (>): Continuous Commercial Train Movements ('Sectie bezet' / 'Trein gedetecteerd' on Tracks AB, BB, CB, DB) During Switching",
         ha='center', va='center', fontsize=8.5, fontweight='bold', color='#1E40AF')

ax3.set_yticks([0.0, 1.0, 2.0, 3.0, 4.0])
ax3.set_yticklabels([
    "Live Train Traffic\n(Tracks AB/BB/CB/DB)",
    "Tunnel Availability\n(Beschik. Indicator)",
    "Lighting Feed A\n(K1-A .. K6-A)",
    "Lighting Feed B\n(K1-B .. K6-B)",
    "Technical Rooms\n(Doors Open)"
], fontsize=8.5, fontweight='bold', color='#1E293B')

xticks_m = np.arange(0, 33, 2)
ax3.set_xticks(xticks_m)
ax3.set_xticklabels([f"09:{24+m:02d}" for m in xticks_m], fontsize=8.5, fontweight='bold', color='#334155')
ax3.set_xlabel("Local Time on Tuesday, August 25, 2026 (HH:MM) — Exact Boolean Trigger of 'Sluiten tunnelbuis'", fontsize=9.5, fontweight='bold', color='#334155')
ax3.set_title("C. Forensic Reconstruction of the Aug 25 'Sluiten tunnelbuis' Incidents: Overlapping Group A + Group B Lighting Feeder Switching", fontsize=11, fontweight='bold', color='#0F172A', pad=10)
ax3.grid(axis='x', linestyle=':', alpha=0.6)

fig.suptitle("PRORAIL BEST TUNNEL (BETTL) — WORST-CASE SCENARIOS: 'SLUITEN TUNNELBUIS' & 36-HOUR SLA BREACHES",
             fontsize=13.5, fontweight='bold', color='#0F172A', y=0.98)

out_07 = OUT_DIR / "en_07_worst_scenarios_sluiten_and_36h.png"
plt.savefig(out_07, bbox_inches='tight', facecolor=fig.get_facecolor())
plt.close(fig)
if ART_DIR:
    shutil.copy(out_07, ART_DIR / "en_07_worst_scenarios_sluiten_and_36h.png")
print("Saved Chart 07:", out_07)

# ==============================================================================
# CHART 08: REAL TRAIN TRAFFIC DISRUPTION, OPERATOR ALARMS & STANDSTILLS
# ==============================================================================
df_jun_traffic = con.execute(f"""
    SELECT
        strftime(tijd_lokaal, '%Y-%m-%d %H:00:00') AS hr,
        COUNT(*) FILTER (WHERE zone = 'Buis-1W' AND melding = 'Trein gedetecteerd' AND lower(richting) = 'komt') AS det_1w,
        COUNT(*) FILTER (WHERE zone = 'Buis-2O' AND melding = 'Trein gedetecteerd' AND lower(richting) = 'komt') AS det_2o,
        COUNT(*) FILTER (WHERE melding = 'Treinstilstand OA' AND klasse = 'actief' AND lower(richting) = 'komt') AS oa_count
    FROM '{LOG_PATH}'
    WHERE NOT tag_dubbel
      AND tijd_lokaal BETWEEN '2026-06-02 12:00:00' AND '2026-06-08 12:00:00'
    GROUP BY 1
    ORDER BY 1
""").df()

df_tsd_hod = con.execute(f"""
    SELECT
        CAST(strftime(tijd_lokaal, '%H') AS INTEGER) AS hod,
        COUNT(*) FILTER (WHERE melding = 'TSD voorAlarm' AND klasse = 'actief' AND lower(richting) = 'komt') AS vooralarm,
        COUNT(*) FILTER (WHERE melding = 'Treinstilstand' AND klasse = 'actief' AND lower(richting) = 'komt') AS stilstand,
        COUNT(*) FILTER (WHERE melding = 'Treinstilstand OA' AND klasse = 'actief' AND lower(richting) = 'komt') AS oa
    FROM '{LOG_PATH}'
    WHERE NOT tag_dubbel
      AND tijd_lokaal >= '2026-06-08 00:00:00'
    GROUP BY 1
    ORDER BY 1
""").df()

fig2 = plt.figure(figsize=(16, 10), dpi=180)
fig2.patch.set_facecolor('#F8FAFC')
gs2 = fig2.add_gridspec(2, 2, height_ratios=[1.05, 1.1], width_ratios=[1.02, 1.12], hspace=0.35, wspace=0.18)

# Panel A (Top Full Width): Hourly Train Detections & Tube Closures during June 2-8 PSI Cutover
ax2_1 = fig2.add_subplot(gs2[0, :])
ax2_1.set_facecolor('#FFFFFF')

hrs_x = pd.to_datetime(df_jun_traffic['hr'])
ax2_1.plot(hrs_x, df_jun_traffic['det_1w'], color='#2563EB', linewidth=1.8, label='Buis-1W (Tracks AB/BB) Axle Detections/hr')
ax2_1.plot(hrs_x, df_jun_traffic['det_2o'], color='#059669', linewidth=1.8, label='Buis-2O (Tracks CB/DB) Axle Detections/hr')

ax2_1.axvspan(pd.Timestamp('2026-06-02 21:27:00'), pd.Timestamp('2026-06-03 18:19:00'), color='#FEE2E2', alpha=0.65, label="Jun 2–3 'Sluiten tunnelbuis' (20.9h Buis-1W / 17.4h Buis-2O; 8h Zero-Train Cutover 08:00–16:00)")
ax2_1.axvspan(pd.Timestamp('2026-06-04 10:56:00'), pd.Timestamp('2026-06-04 14:44:00'), color='#FEF3C7', alpha=0.8, label="Jun 4 'Sluiten tunnelbuis' (3.8h All Zones — Trains Running Under Override)")

ax2_1b = ax2_1.twinx()
oa_nonzero = df_jun_traffic[df_jun_traffic['oa_count'] > 0]
ax2_1b.scatter(pd.to_datetime(oa_nonzero['hr']), oa_nonzero['oa_count'], color='#DC2626', s=55, marker='^', zorder=5, label="Operator Alarm: 'Treinstilstand OA' (count/hr)")
ax2_1b.set_ylabel("Operator Alarms ('Treinstilstand OA' / hr)", fontsize=9, fontweight='bold', color='#DC2626')
ax2_1b.set_ylim(0, 18)

ax2_1.set_ylabel("Hourly Train Detections ('Trein gedetecteerd')", fontsize=9.5, fontweight='bold', color='#1E293B')
ax2_1.set_title("A. Train Traffic vs. 'Sluiten tunnelbuis' & 'Treinstilstand OA' During the June 2–8 Commissioning Crisis", fontsize=11, fontweight='bold', color='#0F172A', pad=10)
ax2_1.grid(True, linestyle=':', alpha=0.6)
lines1, labels1 = ax2_1.get_legend_handles_labels()
lines2, labels2 = ax2_1b.get_legend_handles_labels()
ax2_1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=8, ncol=2, framealpha=0.95)

# Panel B (Bottom Left): Post-Commissioning (Jun 8 - Oct 27) TSD Pre-Alarms & Standstills by Hour of Day
ax2_2 = fig2.add_subplot(gs2[1, 0])
ax2_2.set_facecolor('#FFFFFF')

hod_full = pd.DataFrame({'hod': np.arange(24)}).merge(df_tsd_hod, on='hod', how='left').fillna(0)
ax2_2.bar(hod_full['hod'] - 0.18, hod_full['vooralarm'], width=0.36, color='#F59E0B', label="TSD Pre-Alarm ('TSD voorAlarm')")
ax2_2.bar(hod_full['hod'] + 0.18, hod_full['stilstand'] + hod_full['oa'], width=0.36, color='#DC2626', label="Full Standstill / Operator Alarm ('Treinstilstand' + 'OA')")
ax2_2.axvspan(0.5, 4.5, color='#E2E8F0', alpha=0.6, label='Night Maintenance Window (01:00–05:00)')

ax2_2.set_xticks(np.arange(0, 24))
ax2_2.set_xticklabels([f"{h:02d}h" for h in range(24)], fontsize=7.5, fontweight='bold')
ax2_2.set_xlabel("Hour of Day (Local Time, Jun 8 – Oct 27 Normal Operation)", fontsize=9.5, fontweight='bold', color='#334155')
ax2_2.set_ylabel("Number of Alarm Activations ('komt')", fontsize=9.5, fontweight='bold', color='#334155')
ax2_2.set_title("B. Post-Commissioning Standstill Alarms by Hour (Traffic vs. Night Work)", fontsize=10.2, fontweight='bold', color='#0F172A', pad=10)
ax2_2.grid(axis='y', linestyle=':', alpha=0.6)
ax2_2.legend(loc='upper right', fontsize=7.8, framealpha=0.95)

# Panel C (Bottom Right): Timeline Table of Major Daytime Commercial Train Standstill & Critical Incidents (Post-Jun 8)
ax2_3 = fig2.add_subplot(gs2[1, 1])
ax2_3.set_facecolor('#FFFFFF')
ax2_3.axis('off')

table_data = [
    ["2026-06-09 19:19", "Buis-2O (DB)", "Treinstilstand OA", "Evening train stopped on Track DB -> Operator Alarm"],
    ["2026-06-18 20:54", "Buis-2O (DB)", "Treinstilstand OA", "Commercial train standstill on Track DB -> Operator Alarm"],
    ["2026-06-23 08:29", "Buis-1W (AB)", "Treinstilstand OA", "MORNING RUSH HOUR train stopped on Track AB (Sec 3)"],
    ["2026-07-08 21:13", "All 3 Zones", "OA + UPS-A Storm", "RIO Switch R1 Ring B + UPS-A fault + Train Standstill OA"],
    ["2026-07-15 20:01", "All 3 (18.4h)", "Prio 2 #81120652", "Grid outage Kast 16 -> 400V, UPS-A, Pumps & 8 Fans down"],
    ["2026-07-29 14:19", "Buis-2O (DB)", "Treinstilstand OA", "Midday train stopped on Track DB (Sec 1) -> Operator Alarm"],
    ["2026-08-09 03:18", "Buis-2O (DB)", "TSD DB Unavailable", "Axle counter 12 fault disabled TSD DB (2.0h <36u countdown)"],
    ["2026-08-25 09:26", "Buis-2O & 1W", "3x Sluiten buis", "Overlapping Lighting Group A+B switching in live traffic"],
    ["2026-09-26 10:19", "All 3 (501h)", "2x >36h Breaches", "PA/Evac Alarm failed; RVO 71h late & closed 'Geen onderzoek'"],
    ["2026-09-29 16:34", "Buis-1W (AB)", "2x Rush Standstill", "Two peak standstills (16:34 & 18:51) during >36h SLA breach!"],
]

col_labels = ["Date & Time", "Zone / Track", "Critical Trigger", "Operational & Traffic Impact"]
tbl = ax2_3.table(cellText=table_data, colLabels=col_labels, loc='center', cellLoc='left',
                  colWidths=[0.17, 0.14, 0.20, 0.49])
tbl.auto_set_font_size(False)
tbl.set_fontsize(7.3)
tbl.scale(1.0, 1.42)

for (row_i, col_i), cell in tbl.get_celld().items():
    cell.set_edgecolor('#CBD5E1')
    if row_i == 0:
        cell.set_facecolor('#0F172A')
        cell.get_text().set_color('#FFFFFF')
        cell.get_text().set_weight('bold')
    else:
        if "Sluiten" in table_data[row_i-1][2] or "Breaches" in table_data[row_i-1][2] or "Prio 2" in table_data[row_i-1][2]:
            cell.set_facecolor('#FEF2F2')
            if col_i == 2:
                cell.get_text().set_color('#991B1B')
                cell.get_text().set_weight('bold')
        elif "OA" in table_data[row_i-1][2] or "Rush" in table_data[row_i-1][2]:
            cell.set_facecolor('#FFFBEB')
        else:
            cell.set_facecolor('#FFFFFF')

ax2_3.set_title("C. Chronological Register of High-Impact Traffic & Safety Incidents (Post-Commissioning)", fontsize=10.2, fontweight='bold', color='#0F172A', pad=10)

fig2.suptitle("PRORAIL BEST TUNNEL (BETTL) — REAL TRAIN TRAFFIC DISRUPTION & OPERATOR ALARMS ('TREINSTILSTAND OA')",
              fontsize=13.5, fontweight='bold', color='#0F172A', y=0.98)

out_08 = OUT_DIR / "en_08_train_traffic_disruption_and_oa.png"
plt.savefig(out_08, bbox_inches='tight', facecolor=fig2.get_facecolor())
plt.close(fig2)
if ART_DIR:
    shutil.copy(out_08, ART_DIR / "en_08_train_traffic_disruption_and_oa.png")
print("Saved Chart 08:", out_08)
