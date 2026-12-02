import pandas as pd
import duckdb

# 1. Inspect RVO Excel
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"
df_rvo = pd.read_excel(rvo_path, sheet_name="meldingenlijst-Best")
print("=== RVO SHAPE & DATES ===")
print("Total RVOs:", len(df_rvo))
print("Date range:", df_rvo["Meldingsdatum"].min(), "to", df_rvo["Meldingsdatum"].max())
print("\n=== Top (MLD) Soort technisch object ===")
print(df_rvo["(MLD) Soort technisch object"].value_counts(dropna=False))
print("\n=== Top (GST) Soort technisch object ===")
print(df_rvo["(GST) Soort technisch object"].value_counts(dropna=False))
print("\n=== Top (GST) Omschrijving onderdeel ===")
print(df_rvo["(GST) Omschrijving onderdeel"].value_counts(dropna=False))
print("\n=== Top (MLD) Faalvorm groep tekst / Korte tekst faalvorm ===")
print(df_rvo["(MLD) Korte tekst faalvorm"].value_counts(dropna=False).head(15))
print("\n=== Prio distribution ===")
print(df_rvo["Prio"].value_counts(dropna=False))

print("\n=== ALL 45 RVOs SUMMARY ===")
cols_show = [
    "Melding", "Prio", "Meldingsdatum", "Meldingstijd",
    "(MLD) Soort technisch object", "(GST) Omschrijving onderdeel",
    "Feiten", "FHD min OG", "Korte toelichting verrichte handelingen"
]
for idx, row in df_rvo[cols_show].iterrows():
    print(f"[{idx+1:02d}] {row['Melding']} | Prio {row['Prio']} | {str(row['Meldingsdatum'])[:10]} {row['Meldingstijd']} | MLD:{row['(MLD) Soort technisch object']} | GST:{row['(GST) Omschrijving onderdeel']} | FHD:{row['FHD min OG']}m")
    print(f"     Feiten: {str(row['Feiten'])[:140]}")
    print(f"     Actie : {str(row['Korte toelichting verrichte handelingen'])[:140]}")

# 2. Inspect Logbook availability & storingen via DuckDB
log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
print("\n=== LOGBOOK DATE RANGE & KLASSE ===")
print(duckdb.query(f"""
    SELECT MIN(tijd_lokaal) as min_tijd, MAX(tijd_lokaal) as max_tijd, COUNT(*) as total
    FROM '{log_path}'
""").df())

print("\n=== LOGBOOK KLASSE COUNTS (excluding tag_dubbel) ===")
print(duckdb.query(f"""
    SELECT klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
    GROUP BY klasse, richting
    ORDER BY n DESC
    LIMIT 20
""").df())

print("\n=== LOGBOOK BESCHIKBAARHEID / HERSTEL / BUISMODE MELDINGEN ===")
print(duckdb.query(f"""
    SELECT object, melding, klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND (
        melding ILIKE '%herstel%'
        OR melding ILIKE '%beschik%'
        OR melding ILIKE '%sluiten%'
        OR melding ILIKE '%buis%'
        OR object ILIKE '%beschik%'
      )
    GROUP BY object, melding, klasse, richting
    ORDER BY n DESC
    LIMIT 35
""").df().to_string())

print("\n=== TOP STORINGEN IN LOGBOOK (klasse = 'Storing' or similar) ===")
print(duckdb.query(f"""
    SELECT zone, systeem, object, melding, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND klasse ILIKE '%storing%'
    GROUP BY zone, systeem, object, melding, richting
    ORDER BY n DESC
    LIMIT 30
""").df().to_string())
