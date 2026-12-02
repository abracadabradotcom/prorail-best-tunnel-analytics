import glob
import os
import pandas as pd
import numpy as np
import duckdb

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
mw_glob = "opgeschoonde data/meetwaarden/meetwaarden_2026-*.parquet"

# 1. DOORS ANALYSIS (Emergency Exit Doors 'Vluchtdeur' & Technical Room Doors)
print("=== 1A. EMERGENCY EXIT DOORS (VLUCHTDEUR) IN LOGBOOK ===")
df_vd = duckdb.query(f"""
    SELECT zone, systeem, object, melding, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Vluchtdeur%'
      AND lower(richting) = 'komt'
      AND melding NOT ILIKE '%OPC%'
    GROUP BY ALL
    ORDER BY n DESC
    LIMIT 35
""").df()
print(df_vd.to_string(index=False))

print("\n=== 1B. TECHNICAL ROOM DOORS & 'Tijd ongewenst open' IN SETPOINTS / LOGBOOK ===")
df_tech_doors = duckdb.query(f"""
    SELECT zone, systeem, object, melding, COUNT(*) as n_komt
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (object ILIKE '%deur%' OR object ILIKE '%ruimte%' OR melding ILIKE '%Open (bedrijf)%' OR melding ILIKE '%Ongewenst open%')
      AND object NOT ILIKE '%Vluchtdeur%'
      AND melding NOT ILIKE '%OPC%'
    GROUP BY ALL
    ORDER BY n_komt DESC
    LIMIT 30
""").df()
print(df_tech_doors.to_string(index=False))

# Check Setpoints for 'Tijd ongewenst open' or door counters
sp_files = sorted(glob.glob("niet opgeschoonde data/Setpoints/*.parquet"))
dfs_sp = []
for f in sp_files:
    df = pd.read_parquet(f)
    base = f.replace("\\", "/").split("/")[-1]
    df["snapshot"] = base[:10].replace("_", "-")
    dfs_sp.append(df)
df_sp = pd.concat(dfs_sp, ignore_index=True)
df_sp["val"] = pd.to_numeric(df_sp["Meting"].astype(str).str.replace(",", "."), errors="coerce")
df_sp["is_backup"] = df_sp["Naam"].str.contains(r"\*[A-Z]\.[0-9]+=[A-Z0-9\-]+\*", regex=True, na=False)
sp_clean = df_sp[~df_sp["is_backup"]].copy()
piv_sp = sp_clean.pivot_table(index=["Naam", "Eenheid"], columns="snapshot", values="val", aggfunc="first").reset_index()
piv_sp["diff_88d"] = piv_sp["2026-11-01"] - piv_sp["2026-08-05"]

print("\n=== 1C. DOOR SETPOINTS THAT CHANGED OR HAVE NON-ZERO VALUES ===")
door_sp = piv_sp[piv_sp["Naam"].str.contains("deur|ruimte|open", case=False, na=False)]
print(door_sp[door_sp["diff_88d"] != 0].to_string(index=False))

# 2. PUMP 3 INTER-START INTERVALS & RUN DURATION (PK-N vs PK-Z) + METEO CORRELATION
print("\n=== 2A. PUMP 3 RUN DURATION AND INTER-START INTERVALS (PK-N vs PK-Z) ===")
df_p3_events = duckdb.query(f"""
    SELECT zone, melding, lower(richting) as richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object = 'Vloeistofafvoerpomp 3'
      AND melding = 'In'
      AND lower(richting) IN ('komt', 'gaat')
    ORDER BY zone, tijd_lokaal
""").df()

for z, grp in df_p3_events.groupby("zone"):
    komts = grp[grp["richting"] == "komt"]["tijd_lokaal"].sort_values()
    intervals_min = komts.diff().dt.total_seconds() / 60.0
    intervals_min = intervals_min[(intervals_min > 0.5) & (intervals_min < 240)]
    print(f"Zone {z}: Total starts = {len(komts)}, Median interval = {intervals_min.median():.1f} min, P10 = {np.percentile(intervals_min, 10):.1f} min, P90 = {np.percentile(intervals_min, 90):.1f} min")

# Check daily starts vs Meteo maaiveld humidity/temperature/wind
print("\n=== 2B. DAILY PUMP STARTS VS TUNNEL METEO MAAIVELD (HUMIDITY & TEMP) ===")
df_meteo_daily = duckdb.query(f"""
    SELECT CAST(tijd_lokaal AS DATE) as fecha,
           AVG(CASE WHEN grootheid = 'Luchtvochtigheid' THEN Meting ELSE NULL END) as avg_hum,
           MAX(CASE WHEN grootheid = 'Luchtvochtigheid' THEN Meting ELSE NULL END) as max_hum,
           AVG(CASE WHEN grootheid = 'Temperatuur' AND Meting > -20 THEN Meting ELSE NULL END) as avg_temp
    FROM '{mw_glob}'
    WHERE object = 'Meteo maaiveld'
      AND type_meting = 'Value'
    GROUP BY fecha
    ORDER BY fecha
""").df()

df_p3_daily = duckdb.query(f"""
    SELECT CAST(tijd_lokaal AS DATE) as fecha,
           SUM(CASE WHEN zone = 'PK-N' THEN 1 ELSE 0 END) as starts_pkn,
           SUM(CASE WHEN zone = 'PK-Z' THEN 1 ELSE 0 END) as starts_pkz
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object = 'Vloeistofafvoerpomp 3'
      AND melding = 'In'
      AND lower(richting) = 'komt'
    GROUP BY fecha
    ORDER BY fecha
""").df()

df_pm = pd.merge(df_p3_daily, df_meteo_daily, on="fecha", how="inner")
print("Correlation matrix (Pump starts vs Humidity/Temp):")
print(df_pm[["starts_pkn", "starts_pkz", "avg_hum", "max_hum", "avg_temp"]].corr())
print("\nTop 10 highest pump start days:")
print(df_pm.sort_values("starts_pkn", ascending=False).head(10).to_string(index=False))

# 3. ENERGY & UPS ANALYSIS (Power Outages July 15-16, UPS Bypass, Real Power kW vs Setpoints)
print("\n=== 3A. REAL POWER (kW) IN MEETWAARDEN VS SETPOINT COUNTER (kWh) ===")
df_kw = duckdb.query(f"""
    SELECT zone, systeem, object,
           ROUND(MIN(Meting), 2) as min_kw,
           ROUND(AVG(Meting), 2) as avg_kw,
           ROUND(MAX(Meting), 2) as max_kw,
           ROUND(AVG(Meting) * 88 * 24, 0) as est_kwh_88d
    FROM '{mw_glob}'
    WHERE grootheid = 'Vermogen'
      AND type_meting = 'Value'
    GROUP BY zone, systeem, object
    ORDER BY avg_kw DESC
""").df()
print(df_kw.to_string(index=False))

print("\n=== 3B. WHAT HAPPENED ON JULY 15-16, 2026 (POWER OUTAGE RVOs #81120652 / #81120728) & JULY 8 (UPS-A BYPASS)? ===")
df_outage = duckdb.query(f"""
    SELECT CAST(tijd_lokaal AS DATE) as fecha,
            EXTRACT(HOUR FROM tijd_lokaal) as hora,
           COUNT(*) as total_eventos,
           SUM(CASE WHEN melding ILIKE '%storing%' OR melding ILIKE '%Niet Beschikbaar%' THEN 1 ELSE 0 END) as fallos
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND CAST(tijd_lokaal AS DATE) IN ('2026-07-08', '2026-07-15', '2026-07-16')
      AND lower(richting) = 'komt'
    GROUP BY fecha, hora
    HAVING SUM(CASE WHEN melding ILIKE '%storing%' OR melding ILIKE '%Niet Beschikbaar%' THEN 1 ELSE 0 END) > 20
    ORDER BY fecha, hora
""").df()
print(df_outage.to_string(index=False))

df_ups_log = duckdb.query(f"""
    SELECT zone, systeem, object, melding, COUNT(*) as n_komt
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (object ILIKE '%UPS%' OR object ILIKE '%Energiemonitor%' OR object ILIKE '%Vermogenssch%' OR melding ILIKE '%Spanning%' OR melding ILIKE '%bypass%')
      AND melding NOT ILIKE '%OPC%'
    GROUP BY ALL
    ORDER BY n_komt DESC
    LIMIT 25
""").df()
print("\n=== 3C. TOP UPS & POWER EVENTS IN LOGBOOK ===")
print(df_ups_log.to_string(index=False))
