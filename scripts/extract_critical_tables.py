import duckdb
import pandas as pd

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
mw_glob = "opgeschoonde data/meetwaarden/meetwaarden_2026-*.parquet"

# 1. What happened on 2026-08-25 09:26, 09:39, 09:53 (the ONLY post-June 'Sluiten tunnelbuis' events)?
print("=== 1A. POST-COMMISSIONING 'Sluiten tunnelbuis' (2026-08-25) EXACT EVENTS ===")
print(duckdb.query(f"""
    SELECT tijd_lokaal, zone, systeem, object, melding, klasse, richting
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND tijd_lokaal BETWEEN '2026-08-25 09:25:50' AND '2026-08-25 09:54:30'
      AND melding NOT ILIKE '%Treinnummer%'
      AND melding NOT ILIKE '%TSD bezet%'
      AND melding NOT ILIKE '%Trein gedetecteerd%'
      AND object NOT ILIKE '%Wind%'
    ORDER BY tijd_lokaal
""").df().to_string(index=False))

# 1B. Did trains actually stop during the June 2-4 'Sluiten tunnelbuis' (20.9h in Buis-1W, 17.4h in Buis-2O)?
print("\n=== 1B. HOURLY TRAIN PASSAGES ('Trein gedetecteerd') DURING JUNE 2-4 'Sluiten tunnelbuis' ===")
print(duckdb.query(f"""
    SELECT strftime(tijd_lokaal, '%Y-%m-%d %H:00') as hora,
           SUM(CASE WHEN zone = 'Buis-1W' THEN 1 ELSE 0 END) as det_buis1w,
           SUM(CASE WHEN zone = 'Buis-2O' THEN 1 ELSE 0 END) as det_buis2o
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND tijd_lokaal BETWEEN '2026-06-02 14:00:00' AND '2026-06-04 16:00:00'
      AND melding = 'Trein gedetecteerd'
      AND lower(richting) = 'komt'
    GROUP BY hora
    ORDER BY hora
""").df().to_string(index=False))

# 2. ALL 'Direct herstel < 36 uur' EPISODES >= 0.5 HOURS AND THEIR EXACT CAUSE
print("\n=== 2. ALL 'Direct herstel < 36 uur' EPISODES >= 0.5 HOURS (COUNTDOWNS TOWARD 36H) ===")
df_dh_events = duckdb.query(f"""
    SELECT zone, melding, richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
      AND klasse = 'actief'
      AND melding = 'Direct herstel < 36 uur'
      AND richting IN ('komt', 'gaat')
    ORDER BY zone, tijd_lokaal
""").df()

dh_episodes = []
for zone, grp in df_dh_events.groupby("zone"):
    open_t = None
    for _, r in grp.iterrows():
        if r["richting"] == "komt":
            open_t = r["tijd_lokaal"]
        elif r["richting"] == "gaat" and open_t is not None:
            dur_h = (r["tijd_lokaal"] - open_t).total_seconds() / 3600.0
            dh_episodes.append({"zone": zone, "start": open_t, "end": r["tijd_lokaal"], "dur_hours": round(dur_h, 2)})
            open_t = None

df_dh_ep = pd.DataFrame(dh_episodes)
long_dh = df_dh_ep[df_dh_ep["dur_hours"] >= 0.5].sort_values("dur_hours", ascending=False)
for _, row in long_dh.iterrows():
    t0 = row["start"]
    causes = duckdb.query(f"""
        SELECT DISTINCT zone || ':' || object || ' (' || melding || ')' as c
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND tijd_lokaal BETWEEN TIMESTAMPTZ '{t0}' - INTERVAL 5 SECOND AND TIMESTAMPTZ '{t0}' + INTERVAL 2 SECOND
          AND object NOT ILIKE '%Beschik. Indicator%'
          AND object != ''
          AND lower(richting) = 'komt'
          AND (melding ILIKE '%Niet Beschikbaar%' OR melding ILIKE '%Beperkt beschikbaar%' OR melding ILIKE '%storing%' OR melding ILIKE '%Onvold%')
          AND melding NOT ILIKE '%OPC%'
    """).df()
    c_str = "; ".join(causes["c"].tolist()[:4])
    print(f"{str(t0)[:19]} -> {str(row['end'])[:19]} | {row['zone']:7s} | {row['dur_hours']:6.2f} h | {c_str}")

# 3. ALL 'Operator Alarm' AND TSD ALARMS IN LOGBOOK
print("\n=== 3A. ALL 'Operator Alarm' & CRITICAL ALARM MESSAGES IN LOGBOOK ===")
print(duckdb.query(f"""
    SELECT zone, systeem, object, melding, klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (object ILIKE '%Operator%' OR object ILIKE '%Alarm%' OR melding ILIKE '%voorAlarm%' OR melding ILIKE '%Treinstilstand%' OR melding ILIKE '%Onvold. Vent.%' OR melding ILIKE '%HoogHoog%' OR melding ILIKE '%Brand%')
      AND melding NOT ILIKE '%OPC%'
      AND lower(richting) = 'komt'
    GROUP BY ALL
    ORDER BY n DESC
    LIMIT 40
""").df().to_string(index=False))

# 3B. DAYTIME vs NIGHTTIME 'Treinstilstand' & 'Treinstilstand OA' EPISODES WITH TRAIN NUMBERS
print("\n=== 3B. ALL 'Treinstilstand OA' (OPERATOR ALARM) & DAYTIME (06:00-23:00) 'Treinstilstand' EVENTS ===")
df_ts = duckdb.query(f"""
    SELECT tijd_lokaal, zone, systeem, object, melding
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (melding = 'Treinstilstand OA' OR (melding = 'Treinstilstand' AND EXTRACT(HOUR FROM tijd_lokaal) BETWEEN 6 AND 22))
      AND lower(richting) = 'komt'
    ORDER BY tijd_lokaal
""").df()
print(df_ts.to_string(index=False))
