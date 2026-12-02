# -*- coding: utf-8 -*-
"""
Verified Post-June 8 Operational Analysis for ProRail Challenge
Focus: True commercial operations (2026-06-08 onwards), Persona views (Ivo, Veerle, Samuel),
separating test sequences from actual unexpected failures.
"""
import duckdb
import pandas as pd
import json

con = duckdb.connect()

print("="*60)
print("1. OVERALL DATE RANGE & LOGBOOK ROW COUNT")
print("="*60)
q_range = """
SELECT 
    min(tijd_lokaal) as min_ts, 
    max(tijd_lokaal) as max_ts, 
    count(*) as total_rows,
    count(*) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02') as post_june8_rows
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
"""
print(con.execute(q_range).df())

print("\n" + "="*60)
print("2. DISPONIBILIDAD: SLUITEN TUNNELBUIS & HERSTELPERIODE VERLOPEN")
print("="*60)
q_disp = """
SELECT 
    tijd_lokaal, zone, systeem, object, melding, klasse, richting
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE melding IN ('Sluiten tunnelbuis', 'Herstelperiode verlopen', 'Direct herstel < 36 uur')
  AND NOT tag_dubbel
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
ORDER BY tijd_lokaal
"""
df_disp = con.execute(q_disp).df()
print("Post-June 8 availability alarms count:", len(df_disp))
print(df_disp.to_string())

print("\n" + "="*60)
print("3. TESTS VS FAILURES: TESTPLANNING / TESTHISTORIE")
print("="*60)
try:
    q_tests = """
    SELECT min(tijd_lokaal), max(tijd_lokaal), count(*), count(DISTINCT melding)
    FROM read_parquet('opgeschoonde data/logboek/testhistorie.parquet')
    """
    print(con.execute(q_tests).df())
except Exception as e:
    print("testhistorie query error:", e)

q_test_mld = """
SELECT melding, count(*) as cnt
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE melding LIKE '%Test%' OR melding LIKE '%test%'
  AND NOT tag_dubbel
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY melding
ORDER BY cnt DESC
LIMIT 20
"""
print(con.execute(q_test_mld).df())

print("\n" + "="*60)
print("4. VEERLE PERSPECTIVE: FREQUENT FAILURES BY OBJECT (POST JUNE 8)")
print("="*60)
q_veerle = """
SELECT 
    bouwdeel,
    systeem,
    object,
    melding,
    count(*) as fault_count
FROM (
    SELECT zone as bouwdeel, systeem, object, melding
    FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
    WHERE (klasse = 'Storing' OR melding LIKE '%Storing%' OR prioklasse IN ('1', '2'))
      AND NOT tag_dubbel
      AND richting = 'komt'
      AND tijd_lokaal >= '2026-06-08 00:00:00+02'
)
GROUP BY bouwdeel, systeem, object, melding
ORDER BY fault_count DESC
LIMIT 30
"""
print(con.execute(q_veerle).df().to_string())

print("\n" + "="*60)
print("5. RVOs POST JUNE 8 ANALYSIS")
print("="*60)
try:
    df_rvo = pd.read_excel('storingen (RVO\'s)/meldingenlijst-Best-DataChallenge.xlsx')
    print("RVO Columns:", df_rvo.columns.tolist())
    # Identify date column
    date_cols = [c for c in df_rvo.columns if 'datum' in c.lower() or 'tijd' in c.lower() or 'start' in c.lower() or 'gemeld' in c.lower()]
    print("Potential date columns in RVO:", date_cols)
    if 'Gemeld op' in df_rvo.columns:
        df_rvo['Gemeld_dt'] = pd.to_datetime(df_rvo['Gemeld op'], errors='coerce')
        post_j8_rvo = df_rvo[df_rvo['Gemeld_dt'] >= '2026-06-08']
        print(f"Total RVOs: {len(df_rvo)}, Post-June 8: {len(post_j8_rvo)}")
        print("\nPost-June 8 RVO summary by System:")
        sys_col = [c for c in df_rvo.columns if 'systeem' in c.lower() or 'installatie' in c.lower() or 'object' in c.lower()][0]
        print(post_j8_rvo[sys_col].value_counts())
        prio_col = [c for c in df_rvo.columns if 'prio' in c.lower()][0]
        print("\nPost-June 8 RVO by Priority:")
        print(post_j8_rvo[prio_col].value_counts())
        print("\nPost-June 8 Prio 1 & 2 RVOs:")
        prio_high = post_j8_rvo[post_j8_rvo[prio_col].astype(str).str.contains('1|2', na=False)]
        cols_show = ['Rapportnummer', 'Gemeld op', prio_col, sys_col, 'Korte omschrijving', 'Oorzaak code']
        cols_present = [c for c in cols_show if c in df_rvo.columns]
        print(prio_high[cols_present].to_string())
except Exception as e:
    print("Error reading RVO excel:", e)
