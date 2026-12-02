# -*- coding: utf-8 -*-
"""
Part 3 of Q&A Alignment Verification:
1. Fan motor current in meetwaarden (pre vs post June 8)
2. Fan 2, Fan 8, Fan 14 exact dates of faults & test failures post June 8
3. Rookluiken 1-4 (why do they open/close 194-346 times per month?)
4. Lifts 1, 2, 3 (why did Lift 1 stop having Verzamelstoring on July 18, and why did Setpoints reset?)
5. False Alarms vs Real RVOs ("Boy Who Cried Wolf" index for Tunnel Operations / Ivo)
"""
import duckdb

con = duckdb.connect()

print("="*75)
print("1. FAN MOTOR CURRENT IN MEETWAARDEN (PRE vs POST JUNE 8)")
print("="*75)
q_fan_curr = """
SELECT 
    zone, object,
    count(*) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02' AND Meting > 10) as post_j8_active,
    round(max(Meting) FILTER (WHERE tijd_lokaal < '2026-06-08 00:00:00+02'), 1) as pre_j8_max,
    round(max(Meting) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02'), 1) as post_j8_max,
    round(avg(Meting) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02' AND Meting > 10), 1) as post_j8_avg,
    count(*) FILTER (WHERE tijd_lokaal >= '2026-06-08 00:00:00+02' AND Meting > 200) as post_j8_gt200
FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_*.parquet')
WHERE object LIKE 'Tunnelventilator%'
  AND grootheid = 'Motorstroom'
  AND type_meting = 'Max'
  AND SUBSTR(Naam, -1) != '*'
GROUP BY zone, object
ORDER BY post_j8_max DESC NULLS LAST
"""
for r in con.execute(q_fan_curr).fetchall():
    print(f"  {r[0]:8s} | {r[1]:20s} | Post-J8 Active(>10A): {r[2]:5d} | Pre-J8 Max: {str(r[3]):>7s} A | Post-J8 Max: {str(r[4]):>7s} A | Post-J8 Avg(>10A): {str(r[5]):>6s} A | >200A: {r[6]:4d}")

print("\n--- WHEN DID FAN 14 HAVE >200A SPIKES? ---")
q_f14 = """
SELECT CAST(tijd_lokaal AS VARCHAR)[:19] as ts, type_meting, Meting
FROM read_parquet('opgeschoonde data/meetwaarden/meetwaarden_*.parquet')
WHERE zone = 'Buis-1W' AND object = 'Tunnelventilator 14'
  AND grootheid = 'Motorstroom' AND Meting > 100
  AND SUBSTR(Naam, -1) != '*'
ORDER BY tijd_lokaal
LIMIT 40
"""
for r in con.execute(q_f14).fetchall():
    print(f"  {r[0]} | {r[1]:8s} | {r[2]:8.1f} A")

print("\n" + "="*75)
print("2. WHEN DID FAN TESTS RUN POST JUNE 8?")
print("="*75)
q_ft_dates = """
SELECT 
    CAST(tijd_lokaal AS VARCHAR)[:16] as ts_min,
    zone, melding, count(DISTINCT object) as fans_involved,
    STRING_AGG(DISTINCT REPLACE(object, 'Tunnelventilator ', 'F'), ',' ORDER BY REPLACE(object, 'Tunnelventilator ', 'F')) as fan_list
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE object LIKE 'Tunnelventilator%'
  AND melding IN ('Test actief', 'Test geslaagd', 'Test niet geslaagd', 'Test onderbroken')
  AND NOT tag_dubbel
  AND richting IN ('komt', 'Komt')
  AND tijd_lokaal >= '2026-06-08 00:00:00+02'
GROUP BY ts_min, zone, melding
ORDER BY ts_min, zone, melding
"""
for r in con.execute(q_ft_dates).fetchall():
    print(f"  {r[0]} | {r[1]:8s} | {r[2]:20s} | n={r[3]:2d} | {r[4]}")

print("\n" + "="*75)
print("3. WHY DO ROOKLUIKEN 1-4 OPEN/CLOSE 200-346 TIMES PER MONTH?")
print("="*75)
q_rook_sample = """
SELECT CAST(tijd_lokaal AS VARCHAR)[:19] as ts, object, melding, klasse, richting
FROM read_parquet('opgeschoonde data/logboek/bedrijfsvoering_plus.parquet')
WHERE object = 'Rookluik 1'
  AND NOT tag_dubbel
  AND tijd_lokaal >= '2026-10-01 00:00:00+02'
ORDER BY tijd_lokaal
LIMIT 25
"""
for r in con.execute(q_rook_sample).fetchall():
    print(f"  {r[0]} | {r[1]:12s} | {r[2]:20s} | {r[3]:10s} | {r[4]}")
