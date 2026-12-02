import pandas as pd
import numpy as np
import duckdb
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = "Segoe UI"
plt.rcParams["axes.edgecolor"] = "#cccccc"
plt.rcParams["axes.linewidth"] = 0.8

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"

# 1. Inspect exact chronological state transitions of Beschik. Indicator (klasse = 'actief')
df_bi_act = duckdb.query(f"""
    SELECT zone, melding, richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
      AND klasse = 'actief'
      AND richting IN ('komt', 'gaat')
    ORDER BY zone, tijd_lokaal, richting
""").df()

# Pair each 'komt' with the immediately next 'gaat' of the SAME (zone, melding)
ep_clean = []
for (zone, melding), grp in df_bi_act.groupby(["zone", "melding"]):
    grp = grp.sort_values("tijd_lokaal")
    open_komt = None
    for _, r in grp.iterrows():
        if r["richting"] == "komt":
            open_komt = r["tijd_lokaal"]
        elif r["richting"] == "gaat" and open_komt is not None:
            dur_min = (r["tijd_lokaal"] - open_komt).total_seconds() / 60.0
            ep_clean.append({
                "zone": zone,
                "melding": melding,
                "inicio": open_komt,
                "fin": r["tijd_lokaal"],
                "duracion_min": dur_min,
                "duracion_h": dur_min / 60.0
            })
            open_komt = None

df_ep_clean = pd.DataFrame(ep_clean)
print("=== EPISODIOS REALES DE BESCHIK. INDICATOR (klasse = 'actief', último komt -> siguiente gaat) ===")
res_clean = df_ep_clean.groupby(["zone", "melding"]).agg(
    Episodios=("duracion_min", "count"),
    Total_Horas=("duracion_h", lambda s: round(s.sum(), 1)),
    Mediana_Min=("duracion_min", lambda s: round(s.median(), 1)),
    P90_Horas=("duracion_h", lambda s: round(np.percentile(s, 90), 1)),
    Max_Horas=("duracion_h", lambda s: round(s.max(), 1))
)
print(res_clean.to_string())

print("\n=== DETALLE DE EPISODIOS 'Herstelperiode verlopen' y 'Sluiten tunnelbuis' > 5 min ===")
crit = df_ep_clean[
    df_ep_clean["melding"].isin(["Herstelperiode verlopen", "Sluiten tunnelbuis"])
    & (df_ep_clean["duracion_min"] > 5)
].sort_values("inicio")
print(crit.to_string(index=False))

# 2. Match the 27 RVOs (Jun-Oct) with exact logbook alarms within ±24h
df_rvo = pd.read_excel(rvo_path, sheet_name="meldingenlijst-Best")
def clasificar_subsistema(feit):
    f = str(feit).lower()
    if any(k in f for k in ["vluchtdeur", "deur open", "deurmelding"]):
        return "Puertas (Evacuación / Técnicas)"
    if any(k in f for k in ["verlichting", "lampen", "noodverlichting", "armaturen"]):
        return "Iluminación (Perron / Túnel)"
    if any(k in f for k in ["brand", "bmc", "handbrandmelder", "sirene", "gevaarlicht"]):
        return "Detección Incendios / BMC"
    if "lift" in f:
        return "Ascensores (Lift 1/2/3)"
    if any(k in f for k in ["ups", "energiebedrijf", "uitval energie"]):
        return "Energía y UPS (UPS-A / UPS-B)"
    if any(k in f for k in ["pomp", "vloeistofafvoer"]):
        return "Bombas y Drenaje (PK-N / PK-Z)"
    if any(k in f for k in ["ventilat", "motorbediendeklep"]):
        return "Ventilación y Compuertas"
    if any(k in f for k in ["omroep", "alarminstal"]):
        return "Megafonía / Evacuación (OAI)"
    return "Otros"

df_rvo["Subsistema"] = df_rvo["Feiten"].apply(clasificar_subsistema)
df_rvo["Timestamp_Inicio"] = pd.to_datetime(
    df_rvo["Meldingsdatum"].astype(str).str[:10] + " " + df_rvo["Meldingstijd"].astype(str)
)
df_rvo["Periodo"] = np.where(df_rvo["Timestamp_Inicio"] >= "2026-06-01", "Jun-Oct 2026 (Con Logbook PSI)", "Ene-May 2026 (Pre-PSI)")

# Generate Chart 1: RVOs by Subsystem and Period + Priority
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), dpi=150)

pivot_periodo = df_rvo.pivot_table(index="Subsistema", columns="Periodo", values="Melding", aggfunc="count", fill_value=0)
pivot_periodo["Total"] = pivot_periodo.sum(axis=1)
pivot_periodo = pivot_periodo.sort_values("Total", ascending=True)

colors_p = {"Ene-May 2026 (Pre-PSI)": "#94a3b8", "Jun-Oct 2026 (Con Logbook PSI)": "#0284c7"}
bottom = np.zeros(len(pivot_periodo))
for col in ["Ene-May 2026 (Pre-PSI)", "Jun-Oct 2026 (Con Logbook PSI)"]:
    if col in pivot_periodo.columns:
        vals = pivot_periodo[col].values
        axes[0].barh(pivot_periodo.index, vals, left=bottom, label=col, color=colors_p[col], height=0.65)
        bottom += vals

for i, tot in enumerate(pivot_periodo["Total"]):
    axes[0].text(tot + 0.25, i, f"{int(tot)}", va="center", fontweight="bold", color="#1e293b")

axes[0].set_title("45 Averías Reales (RVO) por Subsistema y Periodo", fontsize=12, fontweight="bold", pad=10)
axes[0].set_xlabel("Número de tickets RVO")
axes[0].set_xlim(0, 15.5)
axes[0].legend(loc="lower right", frameon=True)
axes[0].grid(axis="x", linestyle="--", alpha=0.4)

# Subplot 2: Top 10 instalaciones con más "Verzamelstoring / Storing" en Logbook vs RVOs reales
top_log = duckdb.query(f"""
    SELECT object || ' (' || COALESCE(zone, '') || ')' as inst, COUNT(*) as alarmas_logbook
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (melding ILIKE '%storing%' OR klasse = 'Storing')
      AND melding NOT ILIKE '%OPC%'
      AND object != ''
    GROUP BY inst
    ORDER BY alarmas_logbook DESC
    LIMIT 10
""").df().sort_values("alarmas_logbook", ascending=True)

bars = axes[1].barh(top_log["inst"], top_log["alarmas_logbook"], color="#e11d48", height=0.65, alpha=0.85)
for b in bars:
    w = b.get_width()
    axes[1].text(w + 10, b.get_y() + b.get_height()/2, f"{int(w)}", va="center", fontsize=9, fontweight="bold")

axes[1].set_title("Top 10 Objetos con más Alarmas de Fallo en Logbook (Jun–Oct)", fontsize=12, fontweight="bold", pad=10)
axes[1].set_xlabel("Eventos 'Storing / Verzamelstoring' (komt, sin OPC)")
axes[1].set_xlim(0, 680)
axes[1].grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/01_rvo_y_alarmas_logbook.png", bbox_inches="tight")
plt.close()

# Generate Chart 2: Indicador de Disponibilidad (Episodios y Disparadores)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.2), dpi=150)

bi_piv = df_ep_clean[df_ep_clean["melding"] != "Geen actie"].pivot_table(
    index="zone", columns="melding", values="duracion_min", aggfunc="count", fill_value=0
)
cols_order = [c for c in ["Direct herstel < 36 uur", "Herstelperiode verlopen", "Sluiten tunnelbuis"] if c in bi_piv.columns]
bi_piv = bi_piv[cols_order]

x = np.arange(len(bi_piv.index))
width = 0.25
palette_bi = {"Direct herstel < 36 uur": "#f59e0b", "Herstelperiode verlopen": "#ea580c", "Sluiten tunnelbuis": "#dc2626"}

for idx_c, col in enumerate(cols_order):
    offset = (idx_c - 1) * width
    rects = axes[0].bar(x + offset, bi_piv[col], width, label=col, color=palette_bi[col])
    for r in rects:
        h = r.get_height()
        axes[0].text(r.get_x() + r.get_width()/2, h + 1, f"{int(h)}", ha="center", va="bottom", fontsize=9, fontweight="bold")

axes[0].set_xticks(x)
axes[0].set_xticklabels(bi_piv.index, fontsize=10, fontweight="bold")
axes[0].set_ylabel("Número de episodios (Jun–Oct 2026)")
axes[0].set_ylim(0, 80)
axes[0].set_title("Transiciones del Indicador de Disponibilidad por Zona", fontsize=12, fontweight="bold", pad=10)
axes[0].legend(frameon=True)
axes[0].grid(axis="y", linestyle="--", alpha=0.4)

# Disparadores de Direct herstel < 36 uur (por objeto)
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
    SELECT c.obj_label, COUNT(DISTINCT d.t_bi) as episodios_disparados
    FROM dh_komt d
    JOIN candidatos c
      ON c.t_cand BETWEEN d.t_bi - INTERVAL 3 SECOND AND d.t_bi + INTERVAL 1 SECOND
    GROUP BY c.obj_label
    ORDER BY episodios_disparados DESC
    LIMIT 10
""").df().sort_values("episodios_disparados", ascending=True)

bars2 = axes[1].barh(df_trig_obj["obj_label"], df_trig_obj["episodios_disparados"], color="#d97706", height=0.65)
for b in bars2:
    w = b.get_width()
    axes[1].text(w + 0.8, b.get_y() + b.get_height()/2, f"{int(w)}", va="center", fontsize=9, fontweight="bold")

axes[1].set_title("Top 10 Instalaciones que Disparan 'Direct herstel < 36 uur'", fontsize=12, fontweight="bold", pad=10)
axes[1].set_xlabel("Episodios de 'Direct herstel < 36 uur' coincidentes (±3 seg)")
axes[1].set_xlim(0, max(df_trig_obj["episodios_disparados"]) + 8)
axes[1].grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/02_disponibilidad_y_disparadores.png", bbox_inches="tight")
plt.close()
print("\nGráficas guardadas en outputs/01_rvo_y_alarmas_logbook.png y outputs/02_disponibilidad_y_disparadores.png")
