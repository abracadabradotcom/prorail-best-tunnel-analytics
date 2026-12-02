# -*- coding: utf-8 -*-
"""
Part 2 of Q&A Alignment Verification:
1. When did Lifts 1, 2, 3 get reset or stopped? (Logbook + RVO check)
2. Smoke Dampers (Rookluiken 1-4) 715 actuations between Aug 20 and Nov 1 - why?
3. Ventilation Fans (JLA) test results & current spikes (Fan 2, Fan 8, Fan 14) - pre vs post June 8
4. False Alarms vs Real RVOs ("Boy Who Cried Wolf" index for Tunnel Operations / Ivo)
5. Regulatory Compliance Report card for Competent Authorities (Asset Management / Samuel)
"""
import duckdb

con = duckdb.connect()

print("="*75)
print("1. LIFT 1, 2, 3 MONTHLY ACTIVITY & FAULT TIMELINE (WHY DID SETPOINTS DROP?)")
print("="*75)
q_lifts = """
SELECT 
    CAST(tijd_lokaal AS VARCHAR)[:7] as ym,
    object,
    count(*) FILTER (WHERE melding = 'In' AND richting = 'komt') as in_cnt,
    count(*) FILTER (WHERE melding = 'Niet Beschikbaar' AND richting = 'komt') as nb_cnt,
    count(*) FILTER (WHERE melding = 'Verzamelstoring' AND richting = 'komt') as storing_cnt,
    count(*) FILTER (WHERE melding = 'Blokkeren' AND richting = 'komt') as blok_cnt
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE object IN ('Lift 1', 'Lift 2', 'Lift 3')
  AND NOT tag_dubbel
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY ym, object
ORDER BY object, ym
"""
for r in con.execute(q_lifts).fetchall():
    print(f"  {r[0]} | {r[1]:8s} | In: {r[2]:4d} | Niet Beschikbaar: {r[3]:4d} | Verzamelstoring: {r[4]:4d} | Blokkeren: {r[5]:4d}")

print("\n" + "="*75)
print("2. ROOKLUIKEN 1-4 (SMOKE DAMPERS) ACTIVITY POST JUNE 8")
print("="*75)
q_rook = """
SELECT 
    CAST(tijd_lokaal AS VARCHAR)[:7] as ym,
    object,
    melding,
    count(*) as cnt
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE object LIKE '%Rookluik%'
  AND NOT tag_dubbel
  AND richting IN ('komt', 'Komt')
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY ym, object, melding
HAVING count(*) >= 5
ORDER BY ym, object, cnt DESC
"""
for r in con.execute(q_rook).fetchall():
    print(f"  {r[0]} | {r[1]:15s} | {r[2]:28s} | n={r[3]}")

print("\n" + "="*75)
print("3. TUNNEL VENTILATION FANS (JLA): TEST RESULTS & MOTOR CURRENT SPIKES")
print("="*75)
q_fan_tests = """
SELECT 
    zone, object, melding,
    count(*) FILTER (WHERE tijd_lokaal < '2026-06-08 00:00:00+02') as pre_jun8,
    count(*) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02') as post_jun8
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE object LIKE 'Tunnelventilator%'
  AND (melding LIKE '%Test%' OR melding LIKE '%Storing%' OR melding = 'Verzamelstoring' OR melding = 'Niet Beschikbaar')
  AND NOT tag_dubbel
  AND richting IN ('komt', 'Komt')
GROUP BY zone, object, melding
HAVING count(*) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02') >= 3
   OR melding LIKE '%Test%'
ORDER BY zone, object, melding
"""
for r in con.execute(q_fan_tests).fetchall():
    if r[4] > 0 or 'niet geslaagd' in r[2].lower():
        print(f"  {r[0]:8s} | {r[1]:20s} | {r[2]:26s} | Pre-Jun8: {r[3]:3d} | Post-Jun8: {r[4]:3d}")

print("\n--- FAN MOTOR CURRENT IN MEETWAARDEN (POST JUNE 8) ---")
q_fan_curr = """
SELECT 
    zone, object,
    count(*) as total_samples,
    count(*) FILTER (WHERE waarde > 10) as active_samples,
    round(max(waarde), 1) as max_amp,
    round(avg(waarde) FILTER (WHERE waarde > 10), 1) as avg_active_amp,
    count(*) FILTER (WHERE waarde > 200) as spike_over_200a
FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_*.parquet')
WHERE object LIKE 'Tunnelventilator%'
  AND grootheid = 'Motorstroom'
  AND type = 'Max'
  AND NOT tag_dubbel
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY zone, object
HAVING max(waarde) > 50
ORDER BY max_amp DESC
"""
try:
    for r in con.execute(q_fan_curr).fetchall():
        print(f"  {r[0]:8s} | {r[1]:20s} | Active samples (>10A): {r[3]:5d} | Max: {r[4]:7.1f} A | Avg (>10A): {str(r[5]):>6s} A | Spikes >200A: {r[6]:4d}")
except Exception as e:
    print("Fan current query error:", e)
    cols_mw = con.execute("DESCRIBE SELECT * FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_2026-06.parquet') LIMIT 1").fetchall()
    print("Meetwaarden cols:", [c[0] for c in cols_mw])
