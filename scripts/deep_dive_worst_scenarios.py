import duckdb
import pandas as pd
import numpy as np

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
mw_glob = "opgeschoonde data/meetwaarden/meetwaarden_2026-*.parquet"
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"

# 1. FORENSIC ANATOMY OF ALL 'Sluiten tunnelbuis' EPISODES
print("=== 1. ALL 'Sluiten tunnelbuis' EPISODES & THEIR EXACT ROOT-CAUSE TRIGGERS ===")
df_st_events = duckdb.query(f"""
    SELECT zone, melding, richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
      AND klasse = 'actief'
      AND melding = 'Sluiten tunnelbuis'
      AND richting IN ('komt', 'gaat')
    ORDER BY zone, tijd_lokaal
""").df()

st_episodes = []
for zone, grp in df_st_events.groupby("zone"):
    open_t = None
    for _, r in grp.iterrows():
        if r["richting"] == "komt":
            open_t = r["tijd_lokaal"]
        elif r["richting"] == "gaat" and open_t is not None:
            dur_s = (r["tijd_lokaal"] - open_t).total_seconds()
            st_episodes.append({
                "zone": zone,
                "start": open_t,
                "end": r["tijd_lokaal"],
                "dur_sec": round(dur_s, 1),
                "dur_min": round(dur_s / 60.0, 2)
            })
            open_t = None

df_st_ep = pd.DataFrame(st_episodes).sort_values("start").reset_index(drop=True)
print(f"Total 'Sluiten tunnelbuis' episodes across all zones: {len(df_st_ep)}")
print(df_st_ep.to_string())

# Find what triggered each unique 'Sluiten tunnelbuis' timestamp (grouped within 10s)
print("\n=== ROOT CAUSES OF 'Sluiten tunnelbuis' (Events within [-15s, +2s] of start) ===")
df_st_causes = duckdb.query(f"""
    WITH st_starts AS (
        SELECT zone as st_zone, tijd_lokaal as t_st
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object ILIKE '%Beschik. Indicator%'
          AND klasse = 'actief'
          AND melding = 'Sluiten tunnelbuis'
          AND richting = 'komt'
    ),
    cand AS (
        SELECT tijd_lokaal as t_c, zone, systeem, object, melding, klasse, richting
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object NOT ILIKE '%Beschik. Indicator%'
          AND melding NOT ILIKE '%Treinnummer%'
          AND melding NOT ILIKE '%TSD bezet%'
          AND melding NOT ILIKE '%Trein gedetecteerd%'
          AND lower(richting) = 'komt'
          AND (
              melding ILIKE '%Niet Beschikbaar%'
              OR melding ILIKE '%storing%'
              OR melding ILIKE '%Onvold%'
              OR melding ILIKE '%open%'
              OR melding ILIKE '%Test%'
              OR melding ILIKE '%Ketentest%'
              OR melding ILIKE '%Uitval%'
              OR melding ILIKE '%alarm%'
          )
    )
    SELECT s.st_zone, s.t_st, c.zone as c_zone, c.systeem, c.object, c.melding
    FROM st_starts s
    JOIN cand c
      ON c.t_c BETWEEN s.t_st - INTERVAL 15 SECOND AND s.t_st + INTERVAL 2 SECOND
    ORDER BY s.t_st, s.st_zone
""").df()
print(df_st_causes.drop_duplicates().to_string(index=False))

# 2. ALL 'Direct herstel < 36 uur' EPISODES > 30 MINUTES & HOW CLOSE THEY GOT TO 36H
print("\n=== 2.LONGEST 'Direct herstel < 36 uur' COUNTDOWNS (NEAR-MISSES & EXPIRATIONS) ===")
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
            dh_episodes.append({
                "zone": zone,
                "start": open_t,
                "end": r["tijd_lokaal"],
                "dur_hours": round(dur_h, 2)
            })
            open_t = None

df_dh_ep = pd.DataFrame(dh_episodes).sort_values("dur_hours", ascending=False)
print(df_dh_ep[df_dh_ep["dur_hours"] >= 0.5].to_string(index=False))

# Find exact trigger for each 'Direct herstel < 36 uur' episode >= 0.5h
print("\n=== ROOT CAUSES OF LONG 'Direct herstel < 36 uur' EPISODES (>= 0.5 hours) ===")
long_starts = df_dh_ep[df_dh_ep["dur_hours"] >= 0.5][["zone", "start", "end", "dur_hours"]].drop_duplicates(subset=["start", "zone"])
for _, row in long_starts.sort_values("start").iterrows():
    t0 = row["start"]
    z = row["zone"]
    causes = duckdb.query(f"""
        SELECT zone, systeem, object, melding
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND tijd_lokaal BETWEEN TIMESTAMPTZ '{t0}' - INTERVAL 5 SECOND AND TIMESTAMPTZ '{t0}' + INTERVAL 2 SECOND
          AND object NOT ILIKE '%Beschik. Indicator%'
          AND object != ''
          AND lower(richting) = 'komt'
          AND (melding ILIKE '%Niet Beschikbaar%' OR melding ILIKE '%Beperkt beschikbaar%' OR melding ILIKE '%storing%' OR melding ILIKE '%Onvold%')
          AND melding NOT ILIKE '%OPC%'
        GROUP BY ALL
    """).df()
    cause_str = "; ".join([f"{r['zone']}:{r['object']} ({r['melding']})" for _, r in causes.iterrows()])
    print(f"{str(t0)[:19]} -> {str(row['end'])[:19]} | {z:7s} | {row['dur_hours']:5.2f} h | Trigger: {cause_str[:120]}")

# 3. TRAIN TRAFFIC DISRUPTION ANALYSIS: TSD ALARMS, LONG OCCUPATIONS & RVO IMPACT ON TRAINS
print("\n=== 3A. TSD ALARMS / PRE-ALARMS / STILLSTAND IN LOGBOOK ===")
df_tsd_alarms = duckdb.query(f"""
    SELECT zone, systeem, object, melding, klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (object ILIKE '%TSD%' OR object ILIKE '%Treinstilstand%' OR melding ILIKE '%stilstand%' OR melding ILIKE '%vooralarm%')
      AND melding NOT ILIKE 'TSD bezet'
      AND melding NOT ILIKE '%OPC%'
    GROUP BY ALL
    ORDER BY n DESC
""").df()
print(df_tsd_alarms.to_string(index=False))

# Check when 'Treinstilstand' or 'vooralarm' or 'alarm' occurred and which train numbers were in the tunnel!
print("\n=== 3B. TIMESTAMPS OF TSD STILLSTAND / ALARMS & ACTIVE TRAINS ===")
df_tsd_events = duckdb.query(f"""
    SELECT tijd_lokaal, zone, systeem, object, melding, richting
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (object ILIKE '%TSD%' OR object ILIKE '%Treinstilstand%' OR melding ILIKE '%stilstand%' OR melding ILIKE '%vooralarm%')
      AND melding NOT ILIKE 'TSD bezet'
      AND melding NOT ILIKE '%OPC%'
      AND melding NOT ILIKE '%Storing cal mld naar BEV%'
      AND lower(richting) = 'komt'
    ORDER BY tijd_lokaal
""").df()
print(df_tsd_events.to_string(index=False))
