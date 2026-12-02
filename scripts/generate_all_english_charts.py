import os
import shutil
import glob
import pandas as pd
import numpy as np
import duckdb
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = "Segoe UI"
plt.rcParams["axes.edgecolor"] = "#cccccc"
plt.rcParams["axes.linewidth"] = 0.8
os.makedirs("outputs", exist_ok=True)

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
mw_glob = "opgeschoonde data/meetwaarden/meetwaarden_2026-*.parquet"
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"
art_dir = os.getenv("ARTIFACTS_DIR")

# ==============================================================================
# CHART 1 (EN): 45 RVOs BY SUBSYSTEM & TOP 10 LOGBOOK FAULT ALARMS
# ==============================================================================
df_rvo = pd.read_excel(rvo_path, sheet_name="meldingenlijst-Best")

def classify_subsystem_en(feit):
    f = str(feit).lower()
    if any(k in f for k in ["vluchtdeur", "deur open", "deurmelding"]):
        return "Doors (Emergency Exit / Tech)"
    if any(k in f for k in ["verlichting", "lampen", "noodverlichting", "armaturen"]):
        return "Lighting (Platform / Tunnel)"
    if any(k in f for k in ["brand", "bmc", "handbrandmelder", "sirene", "gevaarlicht"]):
        return "Fire Detection / BMC"
    if "lift" in f:
        return "Elevators (Lifts 1/2/3)"
    if any(k in f for k in ["ups", "energiebedrijf", "uitval energie"]):
        return "Power & UPS (UPS-A / UPS-B)"
    if any(k in f for k in ["pomp", "vloeistofafvoer"]):
        return "Drainage Pumps (PK-N / PK-Z)"
    if any(k in f for k in ["ventilat", "motorbediendeklep"]):
        return "Tunnel Fans & Dampers"
    if any(k in f for k in ["omroep", "alarminstal"]):
        return "PA / Evacuation System (OAI)"
    return "Other"

df_rvo["Subsystem"] = df_rvo["Feiten"].apply(classify_subsystem_en)
df_rvo["Start_TS"] = pd.to_datetime(df_rvo["Meldingsdatum"].astype(str).str[:10] + " " + df_rvo["Meldingstijd"].astype(str))
df_rvo["Period"] = np.where(df_rvo["Start_TS"] >= "2026-06-01", "Jun–Oct 2026 (With PSI Logbook)", "Jan–May 2026 (Pre-PSI)")

fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.4), dpi=150)

piv_p = df_rvo.pivot_table(index="Subsystem", columns="Period", values="Melding", aggfunc="count", fill_value=0)
piv_p["Total"] = piv_p.sum(axis=1)
piv_p = piv_p.sort_values("Total", ascending=True)

colors_p = {"Jan–May 2026 (Pre-PSI)": "#94a3b8", "Jun–Oct 2026 (With PSI Logbook)": "#0284c7"}
bottom = np.zeros(len(piv_p))
for col in ["Jan–May 2026 (Pre-PSI)", "Jun–Oct 2026 (With PSI Logbook)"]:
    if col in piv_p.columns:
        vals = piv_p[col].values
        axes[0].barh(piv_p.index, vals, left=bottom, label=col, color=colors_p[col], height=0.65)
        bottom += vals

for i, tot in enumerate(piv_p["Total"]):
    axes[0].text(tot + 0.25, i, f"{int(tot)}", va="center", fontweight="bold", color="#1e293b")

axes[0].set_title("45 Real Fault Tickets (RVO) by Subsystem & Period", fontsize=12, fontweight="bold", pad=10)
axes[0].set_xlabel("Number of RVO Tickets")
axes[0].set_xlim(0, 15.5)
axes[0].legend(loc="lower right", frameon=True)
axes[0].grid(axis="x", linestyle="--", alpha=0.4)

top_log = duckdb.query(f"""
    SELECT object || ' (' || COALESCE(zone, '') || ')' as inst, COUNT(*) as alarm_count
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (melding ILIKE '%storing%' OR klasse = 'Storing')
      AND melding NOT ILIKE '%OPC%'
      AND object != ''
    GROUP BY inst
    ORDER BY alarm_count DESC
    LIMIT 10
""").df().sort_values("alarm_count", ascending=True)

bars = axes[1].barh(top_log["inst"], top_log["alarm_count"], color="#e11d48", height=0.65, alpha=0.88)
for b in bars:
    w = b.get_width()
    axes[1].text(w + 10, b.get_y() + b.get_height()/2, f"{int(w)}", va="center", fontsize=9, fontweight="bold")

axes[1].set_title("Top 10 Components by Fault Alarms in Logbook (Jun–Oct)", fontsize=12, fontweight="bold", pad=10)
axes[1].set_xlabel("'Storing / Verzamelstoring' Events (komt, excl. OPC)")
axes[1].set_xlim(0, 680)
axes[1].grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/en_01_rvo_and_logbook_alarms.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_01_rvo_and_logbook_alarms.png", f"{art_dir}/en_01_rvo_and_logbook_alarms.png")
plt.close()

# ==============================================================================
# CHART 2 (EN): AVAILABILITY INDICATOR TRANSITIONS & TRIGGERS
# ==============================================================================
df_bi_act = duckdb.query(f"""
    SELECT zone, melding, richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
      AND klasse = 'actief'
      AND richting IN ('komt', 'gaat')
    ORDER BY zone, tijd_lokaal, richting
""").df()

ep_clean = []
for (zone, melding), grp in df_bi_act.groupby(["zone", "melding"]):
    grp = grp.sort_values("tijd_lokaal")
    open_komt = None
    for _, r in grp.iterrows():
        if r["richting"] == "komt":
            open_komt = r["tijd_lokaal"]
        elif r["richting"] == "gaat" and open_komt is not None:
            dur_min = (r["tijd_lokaal"] - open_komt).total_seconds() / 60.0
            ep_clean.append({"zone": zone, "melding": melding, "duracion_min": dur_min})
            open_komt = None
df_ep_clean = pd.DataFrame(ep_clean)

fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.2), dpi=150)

bi_piv = df_ep_clean[df_ep_clean["melding"] != "Geen actie"].pivot_table(
    index="zone", columns="melding", values="duracion_min", aggfunc="count", fill_value=0
)
cols_order = [c for c in ["Direct herstel < 36 uur", "Herstelperiode verlopen", "Sluiten tunnelbuis"] if c in bi_piv.columns]
bi_piv = bi_piv[cols_order]

label_map = {
    "Direct herstel < 36 uur": "Direct Repair < 36h",
    "Herstelperiode verlopen": "36h Repair Expired!",
    "Sluiten tunnelbuis": "Close Tunnel Tube"
}
palette_bi = {"Direct herstel < 36 uur": "#f59e0b", "Herstelperiode verlopen": "#ea580c", "Sluiten tunnelbuis": "#dc2626"}

x = np.arange(len(bi_piv.index))
width = 0.25
for idx_c, col in enumerate(cols_order):
    offset = (idx_c - 1) * width
    rects = axes[0].bar(x + offset, bi_piv[col], width, label=label_map[col], color=palette_bi[col])
    for r in rects:
        h = r.get_height()
        axes[0].text(r.get_x() + r.get_width()/2, h + 1, f"{int(h)}", ha="center", va="bottom", fontsize=9, fontweight="bold")

axes[0].set_xticks(x)
axes[0].set_xticklabels(bi_piv.index, fontsize=10, fontweight="bold")
axes[0].set_ylabel("Number of Episodes (Jun–Oct 2026)")
axes[0].set_ylim(0, 80)
axes[0].set_title("Availability Indicator Transitions by Tunnel Zone", fontsize=12, fontweight="bold", pad=10)
axes[0].legend(frameon=True)
axes[0].grid(axis="y", linestyle="--", alpha=0.4)

df_trig_obj = duckdb.query(f"""
    WITH dh_komt AS (
        SELECT DISTINCT tijd_lokaal as t_bi
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object ILIKE '%Beschik. Indicator%'
          AND melding ILIKE '%Direct herstel%'
          AND klasse = 'actief'
          AND lower(richting) = 'komt'
    ),
    candidatos AS (
        SELECT object || ' (' || zone || ')' as obj_label, melding, tijd_lokaal as t_cand
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object NOT ILIKE '%Beschik. Indicator%'
          AND object != ''
          AND lower(richting) = 'komt'
          AND (
              melding ILIKE '%Niet Beschikbaar%'
              OR melding ILIKE '%Beperkt beschikbaar%'
              OR melding ILIKE '%storing%'
          )
          AND melding NOT ILIKE '%OPC%'
    )
    SELECT c.obj_label, COUNT(DISTINCT d.t_bi) as triggered_episodes
    FROM dh_komt d
    JOIN candidatos c
      ON c.t_cand BETWEEN d.t_bi - INTERVAL 3 SECOND AND d.t_bi + INTERVAL 1 SECOND
    GROUP BY c.obj_label
    ORDER BY triggered_episodes DESC
    LIMIT 10
""").df().sort_values("triggered_episodes", ascending=True)

bars2 = axes[1].barh(df_trig_obj["obj_label"], df_trig_obj["triggered_episodes"], color="#d97706", height=0.65)
for b in bars2:
    w = b.get_width()
    axes[1].text(w + 0.8, b.get_y() + b.get_height()/2, f"{int(w)}", va="center", fontsize=9, fontweight="bold")

axes[1].set_title("Top 10 Installations Triggering 'Direct Repair < 36h'", fontsize=12, fontweight="bold", pad=10)
axes[1].set_xlabel("Coincident 'Direct herstel < 36 uur' Transitions (±3 sec)")
axes[1].set_xlim(0, max(df_trig_obj["triggered_episodes"]) + 8)
axes[1].grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/en_02_availability_and_triggers.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_02_availability_and_triggers.png", f"{art_dir}/en_02_availability_and_triggers.png")
plt.close()

# ==============================================================================
# CHART 3 (EN): DRAINAGE PUMPS (PK-N & PK-Z) DAILY STARTS & SETPOINT WORKLOAD
# ==============================================================================
df_p3_daily = duckdb.query(f"""
    SELECT CAST(tijd_lokaal AS DATE) as fecha,
           zone,
           COUNT(*) as arranques
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object = 'Vloeistofafvoerpomp 3'
      AND melding = 'In'
      AND lower(richting) = 'komt'
    GROUP BY fecha, zone
    ORDER BY fecha, zone
""").df()

piv_p3 = df_p3_daily.pivot(index="fecha", columns="zone", values="arranques").fillna(0)
piv_p3_roll = piv_p3.rolling(7, min_periods=1).mean()

fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.2), dpi=150)

axes[0].plot(piv_p3.index, piv_p3["PK-N"], color="#0284c7", alpha=0.25, linewidth=1)
axes[0].plot(piv_p3.index, piv_p3["PK-Z"], color="#e11d48", alpha=0.25, linewidth=1)
axes[0].plot(piv_p3_roll.index, piv_p3_roll["PK-N"], color="#0284c7", linewidth=2.2, label="PK-N Pump 3 (7d MA) — Total: 14,552 starts (median every 15.2 min)")
axes[0].plot(piv_p3_roll.index, piv_p3_roll["PK-Z"], color="#e11d48", linewidth=2.2, label="PK-Z Pump 3 (7d MA) — Total: 10,286 starts (median every 18.8 min)")
axes[0].axvline(pd.to_datetime("2026-10-26"), color="#7f1d1d", linestyle="--", linewidth=1.5, label="RVO #81127554 (Oct 26 PK-Z Fault)")
axes[0].set_title("Daily Starts of Drainage Pump 3 ('Vloeistofafvoerpomp 3')", fontsize=11.5, fontweight="bold", pad=10)
axes[0].set_ylabel("Starts per Day ('In' komt)")
axes[0].legend(loc="upper left", fontsize=8.2, frameon=True)
axes[0].grid(True, linestyle="--", alpha=0.4)

sp_cats = ["PK-N Pump 3\n(JPA600-JP003)", "PK-Z Pump 3\n(JPA700-JP003)", "PK-N Pumps 1 & 2\n(Main Pumps)", "PK-Z Pumps 1 & 2\n(Main Pumps)"]
rate_aug = [1049/15.0, 591/15.0, 0.0, 0.0]
rate_aut = [6757/73.0, 6157/73.0, 0.0, 0.0]

x = np.arange(len(sp_cats))
w = 0.35
b1 = axes[1].bar(x - w/2, rate_aug, w, label="Aug 5 – Aug 20 (15 days)", color="#38bdf8")
b2 = axes[1].bar(x + w/2, rate_aut, w, label="Aug 20 – Nov 1 (73 days)", color="#0369a1")

for b in list(b1) + list(b2):
    h = b.get_height()
    axes[1].text(b.get_x() + b.get_width()/2, h + 1.5, f"{h:.1f}/d", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

axes[1].set_xticks(x)
axes[1].set_xticklabels(sp_cats, fontsize=9.5, fontweight="bold")
axes[1].set_ylabel("Average Starts per Day (Setpoint Counters)")
axes[1].set_ylim(0, 110)
axes[1].set_title("Setpoint Workload: Sump Pump 3 Micro-Cycling vs. Pumps 1 & 2 (0 Starts)", fontsize=11.5, fontweight="bold", pad=10)
axes[1].legend(frameon=True)
axes[1].grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/en_03_pumps_pkn_pkz.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_03_pumps_pkn_pkz.png", f"{art_dir}/en_03_pumps_pkn_pkz.png")
plt.close()

# ==============================================================================
# CHART 4 (EN): TUNNEL VENTILATION FANS (ASYMMETRIC WORKLOAD VS FAULTS & 4,687 A)
# ==============================================================================
df_fan_log = duckdb.query(f"""
    SELECT zone,
           CAST(regexp_extract(object, '[0-9]+') AS INT) as fan_num,
           object,
           SUM(CASE WHEN melding = 'Verzamelstoring' THEN 1 ELSE 0 END) as verzamelstoring,
           SUM(CASE WHEN melding = 'Niet Beschikbaar' THEN 1 ELSE 0 END) as niet_beschikbaar,
           SUM(CASE WHEN melding = 'Test niet geslaagd' THEN 1 ELSE 0 END) as test_fail
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE 'Tunnelventilator%'
      AND lower(richting) = 'komt'
    GROUP BY zone, fan_num, object
    ORDER BY zone, fan_num
""").df()

sp_files = sorted(glob.glob("niet opgeschoonde data/Setpoints/2026_11_01*.parquet"))
df_sp_nov = pd.concat([pd.read_parquet(f) for f in sp_files], ignore_index=True)
df_sp_nov["val"] = pd.to_numeric(df_sp_nov["Meting"].astype(str).str.replace(",", "."), errors="coerce")
df_sp_nov["is_backup"] = df_sp_nov["Naam"].str.contains(r"\*[A-Z]\.[0-9]+=[A-Z0-9\-]+\*", regex=True, na=False)
sp_fan_starts = df_sp_nov[(~df_sp_nov["is_backup"]) & (df_sp_nov["Naam"].str.contains("Tunnelventilator.*Aantal inschakelingen", regex=True))].copy()
sp_fan_starts["zone"] = np.where(sp_fan_starts["Naam"].str.contains("Buis-1W"), "Buis-1W", "Buis-2O")
sp_fan_starts["fan_num"] = sp_fan_starts["Naam"].str.extract(r"Tunnelventilator\s+([0-9]+)")[0].astype(int)

df_fans = pd.merge(df_fan_log, sp_fan_starts[["zone", "fan_num", "val"]], on=["zone", "fan_num"], how="left").rename(columns={"val": "starts_nov"})

fig, axes = plt.subplots(2, 1, figsize=(14, 7.5), dpi=150, sharex=True)

for idx_z, (z, color_s, color_f) in enumerate([("Buis-1W", "#0284c7", "#e11d48"), ("Buis-2O", "#0d9488", "#ea580c")]):
    sub = df_fans[df_fans["zone"] == z].sort_values("fan_num")
    x = np.arange(1, 17)
    w = 0.28
    ax = axes[idx_z]
    b_st = ax.bar(x - w, sub["starts_nov"], w, label="Cumulative Starts (Setpoint Nov 1)", color=color_s, alpha=0.85)
    b_vz = ax.bar(x, sub["verzamelstoring"], w, label="'Verzamelstoring' Fault Alarms (Logbook)", color=color_f, alpha=0.9)
    b_tf = ax.bar(x + w, sub["test_fail"] * 5, w, label="Failed Auto-Tests ('Test niet geslaagd' ×5)", color="#7c3aed", alpha=0.85)

    for b in b_st:
        h = b.get_height()
        if h >= 20:
            ax.text(b.get_x() + b.get_width()/2, h + 2, f"{int(h)}", ha="center", va="bottom", fontsize=8, fontweight="bold", color=color_s)
    for b in b_vz:
        h = b.get_height()
        if h >= 30:
            ax.text(b.get_x() + b.get_width()/2, h + 2, f"{int(h)}", ha="center", va="bottom", fontsize=8, fontweight="bold", color=color_f)

    ax.set_title(f"{z}: Cumulative Starts vs. Fault Alarms ('Verzamelstoring') & Failed Tests per Fan (1–16)", fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Count")
    ax.set_ylim(0, 135)
    ax.legend(loc="upper left", ncol=3, fontsize=8.5, frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

axes[0].annotate("Fan 2 (RVO Oct 1):\n60 faults, 6 failed tests, only 2 starts!", xy=(2, 60), xytext=(2.7, 96),
                 arrowprops=dict(arrowstyle="->", color="#be123c", lw=1.5), fontsize=8.5, fontweight="bold", color="#be123c")
axes[0].annotate("Fan 8:\n54 faults & 7/8 failed tests!", xy=(8, 54), xytext=(5.6, 96),
                 arrowprops=dict(arrowstyle="->", color="#be123c", lw=1.5), fontsize=8.5, fontweight="bold", color="#be123c")
axes[0].annotate("Fan 14:\n57 faults + 4,687 A SPIKE!", xy=(14, 57), xytext=(12.0, 102),
                 arrowprops=dict(arrowstyle="->", color="#7c3aed", lw=1.5), fontsize=8.5, fontweight="bold", color="#7c3aed")

axes[1].set_xticks(np.arange(1, 17))
axes[1].set_xticklabels([f"Fan {i}" for i in range(1, 17)], fontsize=9, fontweight="bold")

plt.tight_layout()
plt.savefig("outputs/en_04_tunnel_fans_workload_and_faults.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_04_tunnel_fans_workload_and_faults.png", f"{art_dir}/en_04_tunnel_fans_workload_and_faults.png")
plt.close()

# ==============================================================================
# CHART 5 (EN): TRAIN DETECTION (Treindetect. 01..19) - HOURS IN DEGRADATION
# ==============================================================================
df_td_top = duckdb.query(f"""
    SELECT object || ' (' || zone || ')' as detector,
           grootheid,
           SUM(CASE WHEN Meting >= 5 THEN 1 ELSE 0 END) / 60.0 as horas_ge_5,
           SUM(CASE WHEN Meting >= 10 THEN 1 ELSE 0 END) / 60.0 as horas_en_10
    FROM '{mw_glob}'
    WHERE object ILIKE 'Treindetect.%'
      AND type_meting = 'Value'
    GROUP BY detector, grootheid
    HAVING SUM(CASE WHEN Meting >= 5 THEN 1 ELSE 0 END) >= 600
    ORDER BY horas_ge_5 DESC
    LIMIT 12
""").df().sort_values("horas_ge_5", ascending=True)

fig, ax = plt.subplots(figsize=(12.5, 5.2), dpi=150)
g_en = df_td_top["grootheid"].replace({"Geen detectie": "Missed Detection ('Geen detectie')", "Aantal foutieve detectie": "False Detection ('Foutieve detectie')"})
labels = df_td_top["detector"] + " — " + g_en
y = np.arange(len(labels))

ax.barh(y, df_td_top["horas_ge_5"], color="#f59e0b", height=0.65, label="Hours with Counter ≥ 5 (Degraded State)")
ax.barh(y, df_td_top["horas_en_10"], color="#dc2626", height=0.65, label="Hours Pegged at 10 (Fault Threshold Reached)")

for i, (h5, h10) in enumerate(zip(df_td_top["horas_ge_5"], df_td_top["horas_en_10"])):
    ax.text(h5 + 8, i, f"{h5:.0f} h ({h10:.0f} h at 10)", va="center", fontsize=8.5, fontweight="bold")

ax.set_yticks(y)
ax.set_yticklabels(labels, fontsize=9, fontweight="bold")
ax.set_xlabel("Accumulated Hours (Jun–Oct 2026)")
ax.set_xlim(0, 680)
ax.set_title("Top 12 Train Detectors by Degradation Duration ('Geen detectie' / 'Foutieve detectie')", fontsize=11.5, fontweight="bold", pad=10)
ax.legend(loc="lower right", frameon=True)
ax.grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/en_05_train_detection_anomalies.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_05_train_detection_anomalies.png", f"{art_dir}/en_05_train_detection_anomalies.png")
plt.close()

# ==============================================================================
# CHART 6 (EN): DOORS (EMERGENCY & TECH ROOMS) + ENERGY / UPS 100x SCALING BUG
# ==============================================================================
fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.2), dpi=150)

# Subplot 1: Top Emergency Exit & Technical Room Doors activity
doors_top = pd.DataFrame([
    {"Door": "Deur 1 alg.tech.ruimte (Rijwiel) — Open (bedrijf)", "Events": 893, "Type": "Tech Room Maintenance"},
    {"Door": "Deur 2 alg.tech.ruimte (Rijwiel) — Unlock (UIT)", "Events": 489, "Type": "Tech Room Maintenance"},
    {"Door": "Deur tech.ruimte West (TR-1W) — Unlock (UIT)", "Events": 353, "Type": "Tech Room Maintenance"},
    {"Door": "Vergrend. Vluchtdeur 3 (TRPH-3W) — Lock (IN)", "Events": 309, "Type": "Emergency Exit Door"},
    {"Door": "Deur tr. Telecom (Rijwiel) — Open (bedrijf)", "Events": 297, "Type": "Tech Room Maintenance"},
    {"Door": "Deur tech.ruimte West (TR-2W) — Unlock (UIT)", "Events": 284, "Type": "Tech Room Maintenance"},
    {"Door": "Vergrend. Vluchtdeur 2 (Buis-2O) — Unlock (UIT)", "Events": 194, "Type": "Emergency Exit Door"},
    {"Door": "Vergrend. Vluchtdeur 2 (Buis-1W) — Unlock (UIT)", "Events": 180, "Type": "Emergency Exit Door"},
    {"Door": "Vergrend. Vluchtdeur 4 (Buis-1W) — Unlock (UIT)", "Events": 165, "Type": "Emergency Exit Door"},
    {"Door": "Vergrend. Vluchtdeur 5 (Buis-1W/2O) — Unlock (UIT)", "Events": 144, "Type": "Emergency Exit Door"},
]).sort_values("Events", ascending=True)

c_doors = ["#0284c7" if t == "Tech Room Maintenance" else "#e11d48" for t in doors_top["Type"]]
bars_d = axes[0].barh(doors_top["Door"], doors_top["Events"], color=c_doors, height=0.65)
for b in bars_d:
    w = b.get_width()
    axes[0].text(w + 12, b.get_y() + b.get_height()/2, f"{int(w)}", va="center", fontsize=8.5, fontweight="bold")

axes[0].set_title("Top Door Events: Tech Room Maintenance vs. Emergency Exits", fontsize=11.5, fontweight="bold", pad=10)
axes[0].set_xlabel("Event Count (Jun–Oct 2026)")
axes[0].set_xlim(0, 1020)
axes[0].grid(axis="x", linestyle="--", alpha=0.4)

# Subplot 2: True Energy Consumed (from kW * 2112h) vs Setpoint Counter (÷100 scaling verification)
energy_comp = pd.DataFrame([
    {"Meter": "Station HKL400-A\n(Main 400V)", "True_MWh": 103.82, "Setpoint_Div100_MWh": 105.70},
    {"Meter": "Station UPS-A\n(T.92 EKE001)", "True_MWh": 35.02, "Setpoint_Div100_MWh": 35.00},
    {"Meter": "Station UPS-B\n(T.92 EKE002)", "True_MWh": 21.28, "Setpoint_Div100_MWh": 22.27},
    {"Meter": "Rijwiel LK1.1.2.\n(T.92 EKC003)", "True_MWh": 12.47, "Setpoint_Div100_MWh": 12.44},
    {"Meter": "Station UPS-A\n(T.96 EKE001)", "True_MWh": 8.71, "Setpoint_Div100_MWh": 11.78},
    {"Meter": "Station UPS-B\n(T.96 EKE004)", "True_MWh": 7.58, "Setpoint_Div100_MWh": 10.83},
])
x_e = np.arange(len(energy_comp))
w_e = 0.35
b_e1 = axes[1].bar(x_e - w_e/2, energy_comp["True_MWh"], w_e, label="Integrated Active Power (kW × 2,112h) [MWh]", color="#10b981")
b_e2 = axes[1].bar(x_e + w_e/2, energy_comp["Setpoint_Div100_MWh"], w_e, label="Setpoint 'Verbruik' Counter ÷ 100 [MWh]", color="#6366f1")

for b in list(b_e1) + list(b_e2):
    h = b.get_height()
    axes[1].text(b.get_x() + b.get_width()/2, h + 1.5, f"{h:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

axes[1].set_xticks(x_e)
axes[1].set_xticklabels(energy_comp["Meter"], fontsize=8.5, fontweight="bold")
axes[1].set_ylabel("Energy over 88 Days (MWh)")
axes[1].set_ylim(0, 122)
axes[1].set_title("Energy Audit: Setpoint 'kWh' Counters Are Unscaled by 100× (0.01 kWh)", fontsize=11.5, fontweight="bold", pad=10)
axes[1].legend(loc="upper right", fontsize=8.5, frameon=True)
axes[1].grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/en_06_doors_ups_and_energy.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/en_06_doors_ups_and_energy.png", f"{art_dir}/en_06_doors_ups_and_energy.png")
plt.close()

print("All 6 English charts generated and copied to artifact folder.")
