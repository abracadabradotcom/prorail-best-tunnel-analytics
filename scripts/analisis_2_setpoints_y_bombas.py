import glob
import pandas as pd
import numpy as np
import duckdb

# 1. Inspect and combine all Setpoints files (05-08, 20-08, 01-11)
sp_files = sorted(glob.glob("niet opgeschoonde data/Setpoints/*.parquet"))
print("=== SETPOINT FILES ===")
dfs_sp = []
for f in sp_files:
    df = pd.read_parquet(f)
    # Extract snapshot date from filename (e.g. 2026_08_05)
    base = f.replace("\\", "/").split("/")[-1]
    snap_date = base[:10].replace("_", "-")
    df["snapshot"] = snap_date
    df["file"] = base
    dfs_sp.append(df)
    print(f"  {base}: {len(df)} rows")

df_sp = pd.concat(dfs_sp, ignore_index=True)
# Clean numeric value in Meting
df_sp["val"] = pd.to_numeric(df_sp["Meting"].astype(str).str.replace(",", "."), errors="coerce")
# Exclude duplicate backup PLC tags ending with '*' before the description or containing '*' in tag?
# Wait: in Naam, '*' precedes T.xx like 'Bettl Buis-2O ... *T.22=CSA220-CS008 ...', whereas backup PLC has '*' at end of tag like 'CSA220-CS008*'
df_sp["is_backup_plc"] = df_sp["Naam"].str.contains(r"\*[A-Z]\.[0-9]+=[A-Z0-9\-]+\*", regex=True, na=False)

print("\n=== UNIQUE UNITS / TYPES OF SETPOINTS (non-backup) ===")
sp_clean = df_sp[~df_sp["is_backup_plc"]].copy()
print(sp_clean.groupby(["Eenheid", "Type"]).size())

# Pivot by (Setpoint ID, Naam, Eenheid) across the 3 snapshots
piv_sp = sp_clean.pivot_table(index=["Setpoint ID", "Naam", "Eenheid"], columns="snapshot", values="val", aggfunc="first").reset_index()
if {"2026-08-05", "2026-08-20", "2026-11-01"}.issubset(piv_sp.columns):
    piv_sp["diff_aug5_aug20"] = piv_sp["2026-08-20"] - piv_sp["2026-08-05"]
    piv_sp["diff_aug20_nov01"] = piv_sp["2026-11-01"] - piv_sp["2026-08-20"]
    piv_sp["diff_total_88d"] = piv_sp["2026-11-01"] - piv_sp["2026-08-05"]

print("\n=== TOP SETPOINT CHANGES (COUNTERS / HOURS / STARTS) BETWEEN 05-08, 20-08 AND 01-11 ===")
changed = piv_sp[piv_sp["diff_total_88d"].abs() > 0].sort_values("diff_total_88d", ascending=False)
print(f"Total setpoints that changed: {len(changed)} out of {len(piv_sp)}")
print(changed[["Naam", "Eenheid", "2026-08-05", "2026-08-20", "2026-11-01", "diff_aug5_aug20", "diff_aug20_nov01", "diff_total_88d"]].head(45).to_string(index=False))

print("\n=== PUMP SETPOINTS / COUNTERS SPECIFICALLY ===")
pump_sp = piv_sp[piv_sp["Naam"].str.contains("pomp|kelder|JPA|blus", case=False, na=False)].sort_values("Naam")
print(pump_sp[["Naam", "Eenheid", "2026-08-05", "2026-08-20", "2026-11-01", "diff_aug5_aug20", "diff_aug20_nov01", "diff_total_88d"]].to_string(index=False))

# 2. Check what 'grootheid' and 'object' exist in meetwaarden_2026-08.parquet
print("\n=== CATALOG OF SIGNALS IN MEETWAARDEN (2026-08) ===")
mw_catalog = duckdb.query("""
    SELECT zone, systeem, object, grootheid, Eenheid, COUNT(*) as n_rows,
           ROUND(MIN(Meting), 2) as min_val, ROUND(AVG(Meting), 2) as avg_val, ROUND(MAX(Meting), 2) as max_val
    FROM 'opgeschoonde data/meetwaarden/meetwaarden_2026-08.parquet'
    WHERE type_meting = 'Value' OR type_meting = 'Average'
    GROUP BY zone, systeem, object, grootheid, Eenheid
    ORDER BY systeem, object, grootheid
""").df()
print(f"Total unique (zone, systeem, object, grootheid) in meetwaarden: {len(mw_catalog)}")
print(mw_catalog.to_string(index=False))
