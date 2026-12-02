# -*- coding: utf-8 -*-
import duckdb
import pandas as pd

con = duckdb.connect()

print("="*70)
print("1. READ 'Toelichting' FROM Signaalwoordenboek BETTL - v4.xlsx")
print("="*70)
df_toel = pd.read_excel("Signaalwoordenboek BETTL - v4.xlsx", sheet_name="Toelichting")
for idx, r in df_toel.iterrows():
    print(f"[{r['onderwerp']}]\n{r['toelichting']}\n")

print("="*70)
print("2. COVERAGE OF OPGESCHOONDE vs NIET OPGESCHOONDE")
print("="*70)
for path in [
    "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet",
    "opgeschoonde data/logboek/testhistorie.parquet",
    "opgeschoonde data/meetwaarden/meetwaarden_*.parquet",
    "niet opgeschoonde data/logboek/*.parquet",
    "niet opgeschoonde data/Meetwaarden/2026-10/*.parquet",
    "niet opgeschoonde data/Setpoints/*.parquet",
    "niet opgeschoonde data/Testhistorie/*.parquet"
]:
    try:
        cols = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}') LIMIT 1").fetchall()
        col_names = [c[0] for c in cols]
        cnt = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
        ts_col = 'tijd_lokaal' if 'tijd_lokaal' in col_names else ('DatumTijd' if 'DatumTijd' in col_names else f'"{col_names[0]}"')
        minmax = con.execute(f"SELECT CAST(min({ts_col}) AS VARCHAR), CAST(max({ts_col}) AS VARCHAR) FROM read_parquet('{path}')").fetchone()
        print(f"Path: {path}\n  Rows: {cnt:,} | Range ({ts_col}): {minmax[0]} -> {minmax[1]}")
    except Exception as e:
        print(f"Path: {path} -> Error: {e}")

print("\n" + "="*70)
print("3. CHECK OCTOBER 28-31 IN NIET OPGESCHOONDE LOGBOEK FOR CRITICAL EVENTS")
print("="*70)
try:
    cols_raw = con.execute("DESCRIBE SELECT * FROM read_parquet('niet opgeschoonde data/logboek/*.parquet') LIMIT 1").fetchall()
    print("Raw logbook cols:", [c[0] for c in cols_raw])
    sample_raw = con.execute("SELECT * FROM read_parquet('niet opgeschoonde data/logboek/*.parquet') LIMIT 5").fetchall()
    for s in sample_raw:
        print(" ", s)
    # Check if there are Sluiten tunnelbuis or Herstelperiode verlopen in Oct 28-31
    crit_raw = con.execute("""
        SELECT * FROM read_parquet('niet opgeschoonde data/logboek/*.parquet')
        WHERE CAST(COLUMNS(*) AS VARCHAR) LIKE '%Sluiten%' OR CAST(COLUMNS(*) AS VARCHAR) LIKE '%Herstelperiode%'
    """).fetchall()
    print(f"Critical events in Oct 28-31 raw logbook: {len(crit_raw)}")
    for c in crit_raw[:20]:
        print(" ", c)
except Exception as e:
    print("Raw logbook check error:", e)
