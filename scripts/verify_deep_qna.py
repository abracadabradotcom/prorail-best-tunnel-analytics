# -*- coding: utf-8 -*-
"""
Deep-dive verification of the exact Q&A questions:
1. When were Fan 14 >200A spikes post-June 8?
2. What are the details of RVO #81125880 (Fan 2) and RVO #81120116 (Lift 1)?
3. Why do Rookluiken open/close so frequently? What signals correlate?
4. What is the false alarm ratio (unneeded dispatches) for Tunnel Operations (Ivo)?
5. The exact timeline of the Sept 26-Oct 22 PA system failure.
"""
import duckdb
import pandas as pd

con = duckdb.connect()

print("="*75)
print("1. FAN 14 CURRENT SPIKES POST JUNE 8")
print("="*75)
q_f14_post = """
SELECT CAST(tijd_lokaal AS VARCHAR)[:19] as ts, type_meting, Meting
FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_*.parquet')
WHERE zone = 'Buis-1W' AND object = 'Tunnelventilator 14'
  AND grootheid = 'Motorstroom'
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
  AND Meting > 100
  AND SUBSTR(Naam, -1) != '*'
ORDER BY tijd_lokaal
"""
rows_f14 = con.execute(q_f14_post).fetchall()
print(f"Total samples with Meting > 100A for Fan 14 post June 8: {len(rows_f14)}")
for r in rows_f14:
    print(" ", r)

print("\n" + "="*75)
print("2. DETAILS OF RVOs FOR FAN 2 (#81125880), LIFT 1 (#81120116), PUMPS, DOORS")
print("="*75)
df_rvo = pd.read_excel('storingen (RVO\'s)/meldingenlijst-Best-DataChallenge.xlsx')
target_rvos = [81125880, 81120116, 81127554, 81120652, 81120728, 81125684, 81125956]
for rvo_id in target_rvos:
    sub = df_rvo[df_rvo['Melding'] == rvo_id]
    if not sub.empty:
        r = sub.iloc[0]
        print(f"\nRVO #{rvo_id} | Prio: {r.get('Prio')} | Date: {str(r.get('Meldingsdatum'))[:10]} {r.get('Meldingstijd')}")
        print(f"  Equipment: {r.get('(MLD) Omschrijving equipment')} | Part: {r.get('(GST) Omschrijving onderdeel')}")
        print(f"  Description: {r.get('(MLD) Korte tekst faalvorm')} | Feiten: {r.get('Feiten')}")
        print(f"  Cause: {r.get('(GST) Omschrijving oorzaak')} | Toelichting: {r.get('Korte toelichting verrichte handelingen')}")
        print(f"  FHD (min): {r.get('FHD min OG')} | Status: {r.get('Functieherstel status')}")

print("\n" + "="*75)
print("3. ROOKLUIKEN: WHAT TRIGGERED OPENINGS?")
print("="*75)
# Check what happens right before/at the moment Rookluik 1 opens on 2026-10-01 00:11
q_rook_ctx = """
SELECT CAST(tijd_lokaal AS VARCHAR)[:19] as ts, zone, systeem, object, melding, klasse, richting
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE tijd_lokaal BETWEEN '2026-10-01 00:10:00+02' AND '2026-10-01 00:13:00+02'
  AND NOT tag_dubbel
ORDER BY tijd_lokaal
"""
for r in con.execute(q_rook_ctx).fetchall():
    print(" ", r)

print("\n" + "="*75)
print("4. FALSE ALARM VS DISPATCH RATIO (THE 'OPERATIONS & IVO' BOY-WHO-CRIED-WOLF INDEX)")
print("="*75)
# Count how many Storing alarms in logbook post-June 8 per system vs how many RVOs were created
q_storing_by_sys = """
SELECT 
    CASE 
        WHEN object LIKE '%Vluchtdeur%' OR object LIKE '%deur%' THEN 'Doors (SCA)'
        WHEN object LIKE '%Lift%' THEN 'Lifts (SMC)'
        WHEN object LIKE '%ventilator%' OR object LIKE '%Ventilatie%' THEN 'Ventilation (JLA)'
        WHEN object LIKE '%pomp%' OR object LIKE '%Pomp%' THEN 'Pumps (JPA)'
        WHEN object LIKE '%Treindetect%' OR object LIKE '%TSD%' THEN 'Train Detection (CSA)'
        WHEN object LIKE '%Lineaire melder%' OR object LIKE '%Brand%' OR object LIKE '%Rookluik%' THEN 'Fire & Evacuation'
        WHEN object LIKE '%UPS%' OR object LIKE '%Energiemonitor%' OR object LIKE '%Verlmoot%' THEN 'Power & Lighting'
        ELSE 'Other'
    END as category,
    count(*) as total_storing_events,
    count(DISTINCT object) as unique_objects
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE (klasse = 'Storing' OR melding LIKE '%Storing%' OR prioklasse IN ('1', '2'))
  AND NOT tag_dubbel
  AND richting IN ('komt', 'Komt')
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY category
ORDER BY total_storing_events DESC
"""
print("Logbook Storing events (komt) post June 8:")
for r in con.execute(q_storing_by_sys).fetchall():
    print(f"  {r[0]:25s} | Events: {r[1]:6d} | Distinct objects: {r[2]:3d}")
