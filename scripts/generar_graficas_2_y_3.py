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
art_dir = os.getenv("ARTIFACTS_DIR")

# ==============================================================================
# GRÁFICA 3: BOMBAS DE DRENAJE (PK-N y PK-Z) + CAÍDAS DE PRESIÓN TR-3O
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
axes[0].plot(piv_p3_roll.index, piv_p3_roll["PK-N"], color="#0284c7", linewidth=2.2, label="PK-N Bomba 3 (media móvil 7d) — Total: 14.552")
axes[0].plot(piv_p3_roll.index, piv_p3_roll["PK-Z"], color="#e11d48", linewidth=2.2, label="PK-Z Bomba 3 (media móvil 7d) — Total: 10.286")
axes[0].axvline(pd.to_datetime("2026-10-26"), color="#7f1d1d", linestyle="--", linewidth=1.5, label="RVO #81127554 (26/10 PK-Z)")
axes[0].set_title("Arranques Diarios de Vloeistofafvoerpomp 3 (PK-N vs. PK-Z)", fontsize=11.5, fontweight="bold", pad=10)
axes[0].set_ylabel("Arranques por día ('In' komt)")
axes[0].legend(loc="upper left", fontsize=8.5, frameon=True)
axes[0].grid(True, linestyle="--", alpha=0.4)

# Subplot 2: Comparativa de tasa de arranques/día según Setpoints (Ago vs Sep-Oct) y minutos con caída de presión TR-3O
sp_cats = ["PK-N Bomba 3\n(JPA600-JP003)", "PK-Z Bomba 3\n(JPA700-JP003)", "PK-N Bombas 1 y 2\n(Grandes)", "PK-Z Bombas 1 y 2\n(Grandes)"]
rate_aug = [1049/15.0, 591/15.0, 0.0, 0.0]
rate_aut = [6757/73.0, 6157/73.0, 0.0, 0.0]

x = np.arange(len(sp_cats))
w = 0.35
b1 = axes[1].bar(x - w/2, rate_aug, w, label="05/08 a 20/08 (15 días)", color="#38bdf8")
b2 = axes[1].bar(x + w/2, rate_aut, w, label="20/08 a 01/11 (73 días)", color="#0369a1")

for b in list(b1) + list(b2):
    h = b.get_height()
    axes[1].text(b.get_x() + b.get_width()/2, h + 1.5, f"{h:.1f}/d", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

axes[1].set_xticks(x)
axes[1].set_xticklabels(sp_cats, fontsize=9.5, fontweight="bold")
axes[1].set_ylabel("Arranques medios por día (Setpoints)")
axes[1].set_ylim(0, 110)
axes[1].set_title("Carga en Setpoints: Bomba 3 (Achique) vs. Bombas 1 y 2 (0 arranques)", fontsize=11.5, fontweight="bold", pad=10)
axes[1].legend(frameon=True)
axes[1].grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/03_bombas_pkn_pkz.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/03_bombas_pkn_pkz.png", f"{art_dir}/03_bombas_pkn_pkz.png")
plt.close()

# ==============================================================================
# GRÁFICA 4: VENTILADORES DE TÚNEL (CARGA ASIMÉTRICA vs. FALLOS Y ANOMALÍA 4687A)
# ==============================================================================
# Datos de los 32 ventiladores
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
    b_st = ax.bar(x - w, sub["starts_nov"], w, label="Arranques acumulados (Setpoint 01/11)", color=color_s, alpha=0.85)
    b_vz = ax.bar(x, sub["verzamelstoring"], w, label="Alarmas 'Verzamelstoring' (Logbook)", color=color_f, alpha=0.9)
    b_tf = ax.bar(x + w, sub["test_fail"] * 5, w, label="Tests fallidos ('Test niet geslaagd' x5)", color="#7c3aed", alpha=0.85)

    for b in b_st:
        h = b.get_height()
        if h >= 20:
            ax.text(b.get_x() + b.get_width()/2, h + 2, f"{int(h)}", ha="center", va="bottom", fontsize=8, fontweight="bold", color=color_s)
    for b in b_vz:
        h = b.get_height()
        if h >= 30:
            ax.text(b.get_x() + b.get_width()/2, h + 2, f"{int(h)}", ha="center", va="bottom", fontsize=8, fontweight="bold", color=color_f)

    ax.set_title(f"{z}: Carga de Arranques vs. Fallos ('Verzamelstoring') y Tests Fallidos por Ventilador (1 a 16)", fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Conteo")
    ax.set_ylim(0, 135)
    ax.legend(loc="upper left", ncol=3, fontsize=8.5, frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

axes[0].annotate("¡Ventilador 2 (RVO 01/10)\n60 fallos y solo 2 arranques!", xy=(2, 60), xytext=(2.8, 95),
                 arrowprops=dict(arrowstyle="->", color="#be123c", lw=1.5), fontsize=8.5, fontweight="bold", color="#be123c")
axes[0].annotate("¡Ventilador 8:\n54 fallos y 7 tests fallidos!", xy=(8, 54), xytext=(5.5, 95),
                 arrowprops=dict(arrowstyle="->", color="#be123c", lw=1.5), fontsize=8.5, fontweight="bold", color="#be123c")
axes[0].annotate("¡Ventilador 14:\n57 fallos + PICO 4.687 A!", xy=(14, 57), xytext=(12.2, 102),
                 arrowprops=dict(arrowstyle="->", color="#7c3aed", lw=1.5), fontsize=8.5, fontweight="bold", color="#7c3aed")

axes[1].set_xticks(np.arange(1, 17))
axes[1].set_xticklabels([f"Vent. {i}" for i in range(1, 17)], fontsize=9, fontweight="bold")

plt.tight_layout()
plt.savefig("outputs/04_ventiladores_carga_y_fallos.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/04_ventiladores_carga_y_fallos.png", f"{art_dir}/04_ventiladores_carga_y_fallos.png")
plt.close()

# ==============================================================================
# GRÁFICA 5: DETECCIÓN DE TRENES (Treindetect. 01..19) - MINUTOS EN FALLO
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
labels = df_td_top["detector"] + " — " + df_td_top["grootheid"]
y = np.arange(len(labels))

ax.barh(y, df_td_top["horas_ge_5"], color="#f59e0b", height=0.65, label="Horas con contador ≥ 5 (Degradación)")
ax.barh(y, df_td_top["horas_en_10"], color="#dc2626", height=0.65, label="Horas clavado en 10 (Umbral de 'Storing' alcanzado)")

for i, (h5, h10) in enumerate(zip(df_td_top["horas_ge_5"], df_td_top["horas_en_10"])):
    ax.text(h5 + 8, i, f"{h5:.0f} h ({h10:.0f} h en 10)", va="center", fontsize=8.5, fontweight="bold")

ax.set_yticks(y)
ax.set_yticklabels(labels, fontsize=9, fontweight="bold")
ax.set_xlabel("Horas acumuladas (Jun–Oct 2026)")
ax.set_xlim(0, 680)
ax.set_title("Top 12 Detectores de Trenes con Mayor Degradación ('Geen detectie' / 'Foutieve detectie')", fontsize=11.5, fontweight="bold", pad=10)
ax.legend(loc="lower right", frameon=True)
ax.grid(axis="x", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("outputs/05_treindetectie_anomalias.png", bbox_inches="tight")
if art_dir:
    shutil.copy("outputs/05_treindetectie_anomalias.png", f"{art_dir}/05_treindetectie_anomalias.png")
plt.close()

print("Gráficas 03, 04 y 05 generadas con éxito.")
