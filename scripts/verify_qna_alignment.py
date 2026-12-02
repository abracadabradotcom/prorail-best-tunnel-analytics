# -*- coding: utf-8 -*-
import duckdb

con = duckdb.connect()

q_sp_all = """
SELECT DatumTijd, Naam, Eenheid, Meting
FROM read_parquet('niet opgeschoonde data/Setpoints/*.parquet')
WHERE SUBSTR(Naam, -1) != '*'
ORDER BY Naam, DatumTijd
"""
sp_all = con.execute(q_sp_all).fetchall()
sp_map = {}
for dt, naam, eenh, val in sp_all:
    # Remove backup PLC '*' if it appears right after CIC code like '=JPA600-JP003*'
    if '* ' in naam:
        continue
    key = f"{naam} [{eenh}]"
    sp_map.setdefault(key, {})[str(dt)[:10]] = val

print("Total unique non-backup Setpoint signals:", len(sp_map))

print("\n--- 1. DRAINAGE & FIRE PUMPS SETPOINTS ---")
for k, v in sorted(sp_map.items()):
    if any(w in k.lower() for w in ['pomp', 'jpa', 'brandblus']):
        print(f"  {k:80s} | 05-08: {str(v.get('05.08.2026','-')):>10s} | 20-08: {str(v.get('20.08.2026','-')):>10s} | 01-11: {str(v.get('01.11.2026','-')):>10s}")

print("\n--- 2. TUNNEL FANS (JLA) SETPOINTS (HOURS & STARTS) ---")
for k, v in sorted(sp_map.items()):
    if 'tunnelventilator' in k.lower() and ('uren' in k.lower() or 'inschakel' in k.lower() or 'aantal' in k.lower()):
        print(f"  {k:80s} | 05-08: {str(v.get('05.08.2026','-')):>10s} | 20-08: {str(v.get('20.08.2026','-')):>10s} | 01-11: {str(v.get('01.11.2026','-')):>10s}")

print("\n--- 3. LIFTS, DOORS & OVERPRESSURE SETPOINTS ---")
for k, v in sorted(sp_map.items()):
    if any(w in k.lower() for w in ['lift', 'overdruk', 'rookluik']):
        if 'uren' in k.lower() or 'aantal' in k.lower():
            print(f"  {k:80s} | 05-08: {str(v.get('05.08.2026','-')):>10s} | 20-08: {str(v.get('20.08.2026','-')):>10s} | 01-11: {str(v.get('01.11.2026','-')):>10s}")

print("\n--- 4. ENERGY METERS SETPOINTS ---")
for k, v in sorted(sp_map.items()):
    if any(w in k.lower() for w in ['energie', 'kwh']):
        print(f"  {k:80s} | 05-08: {str(v.get('05.08.2026','-')):>10s} | 20-08: {str(v.get('20.08.2026','-')):>10s} | 01-11: {str(v.get('01.11.2026','-')):>10s}")
