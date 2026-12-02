import glob
import os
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

# ==============================================================================
# 1. BOMBAS DE DRENAJE (PK-N y PK-Z) Y SISTEMA CONTRA INCENDIOS (TR-3O)
# ==============================================================================
print("=== 1A. EVOLUCIÓN DIARIA DE ARRANQUES DE BOMBAS EN LOGBOOK (PK-N y PK-Z) ===")
# Veamos qué mensajes generan Vloeistofafvoerpomp 1, 2, 3 y Vloeistofafvoerkelder en el logbook
df_pump_msgs = duckdb.query(f"""
    SELECT zone, object, melding, klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (object ILIKE '%pomp%' OR object ILIKE '%kelder%' OR object ILIKE '%Blus%')
    GROUP BY ALL
    ORDER BY n DESC
    LIMIT 35
""").df()
print(df_pump_msgs.to_string())

# Evolución diaria de eventos de Vloeistofafvoerpomp 3 y Vloeistofafvoerkelder
df_pump_daily = duckdb.query(f"""
    SELECT CAST(tijd_lokaal AS DATE) as fecha,
           zone,
           object,
           melding,
           COUNT(*) as eventos
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (object ILIKE '%Vloeistofafvoer%' OR object ILIKE '%Brandblus%' OR object ILIKE '%Blusleiding%' OR object ILIKE '%Persdruk%' OR object ILIKE '%Voordruk%')
    GROUP BY ALL
    ORDER BY fecha, zone, object
""").df()

# Serie temporal de Presiones en TR-3O (Persdruk meting 1, 2, Voordruk meting) y Snelheid Brandbluspomp across all 5 months
print("\n=== 1B. RESUMEN MENSUAL DE PRESIONES Y VELOCIDAD EN TR-3O (MEETWAARDEN JUN-OCT) ===")
df_tr3o_mw = duckdb.query(f"""
    SELECT strftime(tijd_lokaal, '%Y-%m') as mes,
           object,
           grootheid,
           type_meting,
           COUNT(*) as n,
           ROUND(MIN(Meting), 2) as min_v,
           ROUND(AVG(Meting), 2) as avg_v,
           ROUND(MAX(Meting), 2) as max_v,
           SUM(CASE WHEN Meting < 1.0 AND grootheid = 'Meetwaarde' THEN 1 ELSE 0 END) as min_baja_presion,
           SUM(CASE WHEN Meting < 0 THEN 1 ELSE 0 END) as min_negativos
    FROM '{mw_glob}'
    WHERE zone = 'TR-3O'
      AND type_meting IN ('Value', 'Min', 'Max')
    GROUP BY ALL
    ORDER BY object, grootheid, type_meting, mes
""").df()
print(df_tr3o_mw.to_string())

# ==============================================================================
# 2. VENTILADORES DE TÚNEL (Buis-1W y Buis-2O): SETPOINTS, CORRIENTES Y FALLOS
# ==============================================================================
print("\n=== 2A. SETPOINTS DE VENTILADORES DE TÚNEL (05/08 -> 20/08 -> 01/11) ===")
sp_files = sorted(glob.glob("niet opgeschoonde data/Setpoints/*.parquet"))
dfs_sp = []
for f in sp_files:
    df = pd.read_parquet(f)
    base = f.replace("\\", "/").split("/")[-1]
    df["snapshot"] = base[:10].replace("_", "-")
    dfs_sp.append(df)
df_sp = pd.concat(dfs_sp, ignore_index=True)
df_sp["val"] = pd.to_numeric(df_sp["Meting"].astype(str).str.replace(",", "."), errors="coerce")
df_sp["is_backup_plc"] = df_sp["Naam"].str.contains(r"\*[A-Z]\.[0-9]+=[A-Z0-9\-]+\*", regex=True, na=False)
sp_clean = df_sp[~df_sp["is_backup_plc"]].copy()

fan_sp = sp_clean[sp_clean["Naam"].str.contains("Tunnelventilator", case=False, na=False)].pivot_table(
    index=["Naam", "Eenheid"], columns="snapshot", values="val", aggfunc="first"
).reset_index()
fan_sp["diff_total"] = fan_sp["2026-11-01"] - fan_sp["2026-08-05"]
print(fan_sp[fan_sp["Naam"].str.contains("inschakelingen|Uren", case=False, na=False)].to_string(index=False))

print("\n=== 2B. CORRIENTES DE MOTOR (MAX Y AVG CUANDO > 5A) EN MEETWAARDEN (JUN-OCT) ===")
df_fan_mw = duckdb.query(f"""
    SELECT zone,
           object,
           type_meting,
           COUNT(*) as total_min,
           SUM(CASE WHEN Meting > 5.0 THEN 1 ELSE 0 END) as min_activo_gt5A,
           ROUND(AVG(CASE WHEN Meting > 5.0 THEN Meting ELSE NULL END), 2) as avg_corriente_activo,
           ROUND(MAX(Meting), 2) as max_corriente,
           SUM(CASE WHEN Meting > 150.0 THEN 1 ELSE 0 END) as picos_gt150A
    FROM '{mw_glob}'
    WHERE object ILIKE 'Tunnelventilator%'
      AND type_meting IN ('Value', 'Max', 'Average')
    GROUP BY zone, object, type_meting
    ORDER BY zone, length(object), object, type_meting
""").df()
print(df_fan_mw[df_fan_mw["type_meting"] == "Max"].to_string(index=False))

print("\n=== 2C. EVENTOS DE FALLO Y TEST DE VENTILADORES EN LOGBOOK + TESTHISTORIE ===")
df_fan_log = duckdb.query(f"""
    SELECT zone, object, melding, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE 'Tunnelventilator%'
      AND lower(richting) = 'komt'
      AND (melding ILIKE '%storing%' OR melding ILIKE '%Niet Beschikbaar%' OR melding ILIKE '%Test%')
      AND melding NOT ILIKE '%OPC%'
    GROUP BY zone, object, melding
    ORDER BY zone, object, n DESC
""").df()
piv_fan_log = df_fan_log.pivot_table(index=["zone", "object"], columns="melding", values="n", fill_value=0).reset_index()
print(piv_fan_log.to_string(index=False))

# ==============================================================================
# 3. DETECCIÓN DE TRENES (Treindetect. 01..19) Y OCUPACIÓN TSD (Sectie 1..24)
# ==============================================================================
print("\n=== 3A. TOP DETECTORES DE TRENES CON MÁS FALSAS DETECCIONES Y GEEN DETECTIE (JUN-OCT) ===")
df_td_mw = duckdb.query(f"""
    SELECT zone, systeem, object, grootheid,
           ROUND(AVG(Meting), 3) as media_contador,
           ROUND(MAX(Meting), 1) as max_contador,
           SUM(CASE WHEN Meting >= 5 THEN 1 ELSE 0 END) as minutos_ge_5,
           SUM(CASE WHEN Meting >= 10 THEN 1 ELSE 0 END) as minutos_en_10_umbral
    FROM '{mw_glob}'
    WHERE object ILIKE 'Treindetect.%'
      AND type_meting = 'Value'
    GROUP BY zone, systeem, object, grootheid
    HAVING MAX(Meting) >= 3 OR AVG(Meting) >= 0.8
    ORDER BY max_contador DESC, media_contador DESC
""").df()
print(df_td_mw.to_string(index=False))

print("\n=== 3B. ALARMAS DE DETECCIÓN DE TRENES Y TSD EN LOGBOOK ===")
df_td_log = duckdb.query(f"""
    SELECT zone, systeem, object, melding, COUNT(*) as n_komt
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (object ILIKE '%Trein%' OR object ILIKE '%TSD%')
      AND melding NOT ILIKE '%OPC%'
      AND melding NOT ILIKE 'Treinnummer'
    GROUP BY ALL
    ORDER BY n_komt DESC
    LIMIT 30
""").df()
print(df_td_log.to_string(index=False))
