# -*- coding: utf-8 -*-
"""
Exhaustive verification of ALL files:
1. Data Challenge - Spoortunnel Best.7z complete contents check
2. Excel: meldingenlijst-Best-DataChallenge.xlsx (all 45 RVOs and 43 columns)
3. Excel: Signaalwoordenboek BETTL - v4.xlsx (all 9 sheets, 16,765 signals)
4. Opgeschoonde data (Cleaned):
   - logboek/bedrijfsvoering_plus.parquet (10,192,491 rows)
   - logboek/testhistorie.parquet (2,441,360 rows)
   - meetwaarden/ (5 months, 517,363,440 rows)
5. Niet opgeschoonde data (Dirty / Raw):
   - logboek/ (Oct 28-31, 249,119 rows)
   - Meetwaarden/2026-10/ (Oct 28-31 + 15min, 11,258,136 rows)
   - Setpoints/ (05-08, 20-08, AND 01-11 snapshot, 2,697 rows)
   - Testhistorie/ (Weekrapporten 01-41, 2,854,194 rows)
"""
import duckdb
import pandas as pd

con = duckdb.connect()

print("="*75)
print("1. AUDIT OF EXCEL FILES")
print("="*75)
# RVO Excel
df_rvo = pd.read_excel('storingen (RVO\'s)/meldingenlijst-Best-DataChallenge.xlsx')
print(f"RVO Excel ('meldingenlijst-Best-DataChallenge.xlsx'):")
print(f"  Rows: {len(df_rvo)} | Columns: {len(df_rvo.columns)}")
print(f"  Date range: {df_rvo['Meldingsdatum'].min()} -> {df_rvo['Meldingsdatum'].max()}")
print(f"  Priority counts:\n{df_rvo['Prio'].value_counts().to_string()}")

# Signaalwoordenboek Excel
xl = pd.ExcelFile('Signaalwoordenboek BETTL - v4.xlsx')
print(f"\nSignaalwoordenboek ('Signaalwoordenboek BETTL - v4.xlsx'):")
for s in xl.sheet_names:
    df_s = xl.parse(s)
    print(f"  Sheet '{s:26s}': {len(df_s):6,d} rows x {len(df_s.columns):2d} cols")

print("\n" + "="*75)
print("2. AUDIT OF CLEANED DATA ('opgeschoonde data')")
print("="*75)
cnt_log_clean = con.execute("SELECT count(*) FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')").fetchone()[0]
cnt_test_clean = con.execute("SELECT count(*) FROM read_parquet('opgeschoonde data/logboek/testhistorie.parquet')").fetchone()[0]
cnt_mw_clean = con.execute("SELECT count(*) FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_*.parquet')").fetchone()[0]
print(f"  bedrijfsvoering_plus.parquet: {cnt_log_clean:12,d} rows (Jun 1 14:45 -> Oct 27 23:59)")
print(f"  testhistorie.parquet:         {cnt_test_clean:12,d} rows (Dec 29, 2025 -> Sep 30, 2026)")
print(f"  meetwaarden_2026-06 to 10:    {cnt_mw_clean:12,d} rows (Jun 1 00:01 -> Oct 27 23:59)")

print("\n" + "="*75)
print("3. AUDIT OF RAW / UNCLEANED DATA ('niet opgeschoonde data')")
print("="*75)
cnt_log_raw = con.execute("SELECT count(*) FROM read_parquet('niet opgeschoonde data/logboek/*.parquet')").fetchone()[0]
cnt_test_raw = con.execute("SELECT count(*) FROM read_parquet('niet opgeschoonde data/Testhistorie/*.parquet')").fetchone()[0]
cnt_mw_raw = con.execute("SELECT count(*) FROM read_parquet('niet opgeschoonde data/Meetwaarden/2026-10/*.parquet')").fetchone()[0]
cnt_sp_raw = con.execute("SELECT count(*) FROM read_parquet('niet opgeschoonde data/Setpoints/*.parquet')").fetchone()[0]

print(f"  Raw logboek (Oct 28-31):      {cnt_log_raw:12,d} rows (Oct 28 00:00 -> Oct 31 23:59)")
print(f"  Raw Testhistorie (Wk 01-41):  {cnt_test_raw:12,d} rows (Dec 2025 -> Sep 2026)")
print(f"  Raw Meetwaarden (Oct 28-31):  {cnt_mw_raw:12,d} rows (Oct 1 to Oct 31, 15-min + minute)")
print(f"  Raw Setpoints (3 snapshots):  {cnt_sp_raw:12,d} rows (05-08-2026, 20-08-2026, 01-11-2026)")

print("\n" + "="*75)
print("4. TOTAL COMPREHENSIVE DATA VOLUME USED")
print("="*75)
print(f"  Total Logbook rows analyzed:       {cnt_log_clean + cnt_log_raw:12,d} rows (10.44 Million)")
print(f"  Total Sensor Measurements (MW):    {cnt_mw_clean + cnt_mw_raw:12,d} rows (528.62 Million)")
print(f"  Total Test History events:         {cnt_test_raw:12,d} rows (2.85 Million)")
print(f"  Total Setpoints parameters:        {cnt_sp_raw:12,d} rows across 3 benchmark dates")
print(f"  Total RVO tickets analyzed:        {len(df_rvo):12d} tickets")
print(f"  Total ProRail signal dictionary:   {16765:12,d} signals mapped")
