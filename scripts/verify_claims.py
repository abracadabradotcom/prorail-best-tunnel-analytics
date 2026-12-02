import duckdb
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 50)
pd.set_option("display.max_colwidth", 70)

log = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"

rvo = pd.read_excel(rvo_path)
print("=== RVO COLUMNS ===")
print(list(rvo.columns))
print(rvo.head(3).to_string())
print("rows:", len(rvo))
for c in rvo.columns:
    if rvo[c].nunique() <= 15:
        print(f"\n-- {c}:")
        print(rvo[c].value_counts(dropna=False).to_string())

print("\n=== A. Lift events (Verzamelstoring / Niet Beschikbaar) per lift ===")
print(duckdb.query(f"""
    SELECT object, melding, count(*) n
    FROM '{log}'
    WHERE NOT tag_dubbel AND object ILIKE 'Lift%' AND lower(richting)='komt'
      AND melding IN ('Verzamelstoring','Niet Beschikbaar') AND klasse='actief'
    GROUP BY 1,2 ORDER BY 1,2
""").df().to_string(index=False))

print("\n=== B. TSD voorAlarm 'komt' total + Kwiteren of Treinstilstand OA ===")
print(duckdb.query(f"""
    SELECT melding, klasse, lower(richting) r, count(*) n
    FROM '{log}'
    WHERE NOT tag_dubbel AND (melding ILIKE 'TSD voorAlarm' OR melding ILIKE 'Treinstilstand OA')
    GROUP BY 1,2,3 ORDER BY 1,2,3
""").df().to_string(index=False))

print("\n=== C. Onvold. Vent. Beschik. count per zone + episodes >1h ===")
print(duckdb.query(f"""
    SELECT zone, count(*) n FROM '{log}'
    WHERE NOT tag_dubbel AND melding ILIKE 'Onvold. Vent. Beschik.' AND klasse='actief' AND lower(richting)='komt'
    GROUP BY 1 ORDER BY 1
""").df().to_string(index=False))

print("\n=== D. Fans NB on 2026-07-15/16 (object, first komt, last gaat) ===")
print(duckdb.query(f"""
    SELECT zone, object, melding, lower(richting) r, min(tijd_lokaal) t0, max(tijd_lokaal) t1, count(*) n
    FROM '{log}'
    WHERE NOT tag_dubbel AND object ILIKE 'Tunnelventilator%'
      AND melding='Niet Beschikbaar'
      AND tijd_lokaal BETWEEN '2026-07-15 19:50:00' AND '2026-07-16 15:00:00'
    GROUP BY 1,2,3,4 ORDER BY 1,2,4
""").df().to_string(index=False))

print("\n=== E. 'Uitval NET-Spanning' count ===")
print(duckdb.query(f"""
    SELECT melding, klasse, lower(richting) r, count(*) n FROM '{log}'
    WHERE NOT tag_dubbel AND melding ILIKE '%NET-Spanning%' GROUP BY 1,2,3 ORDER BY 1,2,3
""").df().to_string(index=False))

print("\n=== F. Sluiten tunnelbuis episodes: how many Jun 2-7 vs after (zone-level) ===")
print(duckdb.query(f"""
    SELECT CASE WHEN tijd_lokaal < '2026-06-08' THEN 'jun2-7' ELSE 'after' END per,
           zone, count(*) n
    FROM '{log}'
    WHERE NOT tag_dubbel AND object ILIKE '%Beschik. Indicator%' AND klasse='actief'
      AND melding='Sluiten tunnelbuis' AND lower(richting)='komt'
    GROUP BY 1,2 ORDER BY 1,2
""").df().to_string(index=False))

print("\n=== G. Kwiteren Treinstilstand OA count ===")
print(duckdb.query(f"""
    SELECT zone, count(*) n FROM '{log}'
    WHERE NOT tag_dubbel AND melding='Treinstilstand OA' AND klasse='Kwiteren'
    GROUP BY 1 ORDER BY 1
""").df().to_string(index=False))

print("\n=== H. Storing cal mld naar BEV per object ===")
print(duckdb.query(f"""
    SELECT count(*) n FROM '{log}'
    WHERE NOT tag_dubbel AND melding ILIKE '%cal mld naar BEV%' AND lower(richting)='komt'
""").df().to_string(index=False))
