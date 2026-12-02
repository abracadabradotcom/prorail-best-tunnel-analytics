import os
import pandas as pd
import numpy as np
import duckdb
import matplotlib.pyplot as plt

os.makedirs("outputs", exist_ok=True)

log_path = "opgeschoonde data/logboek/bedrijfsvoering_plus.parquet"
rvo_path = "storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx"

# ---------------------------------------------------------
# 1. CARGA Y CLASIFICACIÓN DE LOS 45 RVOs
# ---------------------------------------------------------
df_rvo = pd.read_excel(rvo_path, sheet_name="meldingenlijst-Best")

def clasificar_subsistema(feit):
    f = str(feit).lower()
    if any(k in f for k in ["vluchtdeur", "deur open", "deurmelding"]):
        return "Puertas (Evacuación / Técnicas)"
    if any(k in f for k in ["verlichting", "lampen", "noodverlichting", "armaturen"]):
        return "Iluminación (Perron / Túnel)"
    if any(k in f for k in ["brand", "bmc", "handbrandmelder", "sirene", "gevaarlicht"]):
        return "Detección Incendios / BMC"
    if "lift" in f:
        return "Ascensores (Lift 1/2/3)"
    if any(k in f for k in ["ups", "energiebedrijf", "uitval energie"]):
        return "Energía y UPS (UPS-A / UPS-B)"
    if any(k in f for k in ["pomp", "vloeistofafvoer"]):
        return "Bombas y Drenaje (PK-N / PK-Z)"
    if any(k in f for k in ["ventilat", "motorbediendeklep"]):
        return "Ventilación y Compuertas"
    if any(k in f for k in ["omroep", "alarminstal"]):
        return "Megafonía / Evacuación (OAI)"
    return "Otros"

df_rvo["Subsistema"] = df_rvo["Feiten"].apply(clasificar_subsistema)
df_rvo["Timestamp_Inicio"] = pd.to_datetime(
    df_rvo["Meldingsdatum"].astype(str).str[:10] + " " + df_rvo["Meldingstijd"].astype(str)
)
df_rvo["En_Periodo_PSI"] = df_rvo["Timestamp_Inicio"] >= pd.Timestamp("2026-06-01")

print("=== 1. RESUMEN DE LOS 45 RVOs POR SUBSISTEMA ===")
resumen_subs = df_rvo.groupby("Subsistema").agg(
    Total_RVOs=("Melding", "count"),
    RVOs_Jun_Oct=("En_Periodo_PSI", "sum"),
    Prio_2_Urgentes=("Prio", lambda x: (x == 2).sum()),
    Mediana_FHD_min=("FHD min OG", "median"),
    Max_FHD_min=("FHD min OG", "max")
).sort_values("Total_RVOs", ascending=False)
print(resumen_subs.to_string())

# ---------------------------------------------------------
# 2. ANÁLISIS DEL INDICADOR DE DISPONIBILIDAD (Beschik. Indicator)
# ---------------------------------------------------------
print("\n=== 2. EVENTOS DE 'Beschik. Indicator' EN EL LOGBOOK ===")
df_bi_counts = duckdb.query(f"""
    SELECT zone, systeem, object, melding, klasse, richting, COUNT(*) as n
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
    GROUP BY ALL
    ORDER BY zone, melding, richting
""").df()
print(df_bi_counts.to_string())

# Emparejar komt y gaat para calcular duración exacta en 'Direct herstel < 36 uur'
df_bi_events = duckdb.query(f"""
    SELECT zone, tag, melding, lower(richting) as richting, tijd_lokaal
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND object ILIKE '%Beschik. Indicator%'
      AND lower(richting) IN ('komt', 'gaat')
    ORDER BY zone, melding, tijd_lokaal
""").df()

episodios = []
for (zone, melding), grp in df_bi_events.groupby(["zone", "melding"]):
    t_komt = None
    for _, row in grp.iterrows():
        if row["richting"] == "komt" and t_komt is None:
            t_komt = row["tijd_lokaal"]
        elif row["richting"] == "gaat" and t_komt is not None:
            dur_min = (row["tijd_lokaal"] - t_komt).total_seconds() / 60.0
            episodios.append({
                "zone": zone,
                "melding": melding,
                "inicio": t_komt,
                "fin": row["tijd_lokaal"],
                "duracion_min": dur_min
            })
            t_komt = None

df_ep = pd.DataFrame(episodios)
print("\n=== RESUMEN DE DURACIÓN DE EPISODIOS DEL INDICADOR DE DISPONIBILIDAD ===")
if not df_ep.empty:
    res_ep = df_ep.groupby(["zone", "melding"]).agg(
        Episodios=("duracion_min", "count"),
        Total_Horas=("duracion_min", lambda s: round(s.sum() / 60.0, 2)),
        Media_Min=("duracion_min", lambda s: round(s.mean(), 1)),
        Mediana_Min=("duracion_min", lambda s: round(s.median(), 1)),
        Max_Horas=("duracion_min", lambda s: round(s.max() / 60.0, 2))
    )
    print(res_ep.to_string())

# ¿Qué instala/objeto provoca la entrada en 'Direct herstel < 36 uur'?
# Buscamos qué evento 'Niet Beschikbaar', 'Beperkt beschikbaar' o 'Storing' ocurre en los 10 segundos previos/posteriores al 'komt' de Direct herstel < 36 uur
print("\n=== ¿QUÉ SISTEMAS DISPARAN 'Direct herstel < 36 uur'? (Coincidencia temporal ±5 seg) ===")
df_triggers = duckdb.query(f"""
    WITH dh_komt AS (
        SELECT zone as bi_zone, tijd_lokaal as t_bi
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object ILIKE '%Beschik. Indicator%'
          AND melding ILIKE '%Direct herstel%'
          AND lower(richting) = 'komt'
    ),
    candidatos AS (
        SELECT zone, systeem, object, melding, tijd_lokaal as t_cand
        FROM '{log_path}'
        WHERE NOT tag_dubbel
          AND object NOT ILIKE '%Beschik. Indicator%'
          AND lower(richting) = 'komt'
          AND (
              melding ILIKE '%Niet Beschikbaar%'
              OR melding ILIKE '%Beperkt beschikbaar%'
              OR melding ILIKE '%storing%'
              OR melding ILIKE '%Onvold. Vent.%'
          )
          AND melding NOT ILIKE '%OPC%'
    )
    SELECT d.bi_zone, c.zone as obj_zone, c.systeem, c.object, c.melding, COUNT(*) as veces_coincide
    FROM dh_komt d
    JOIN candidatos c
      ON c.t_cand BETWEEN d.t_bi - INTERVAL 5 SECOND AND d.t_bi + INTERVAL 2 SECOND
    GROUP BY ALL
    ORDER BY veces_coincide DESC
    LIMIT 25
""").df()
print(df_triggers.to_string())

# ---------------------------------------------------------
# 3. TOP INSTALACIONES CON MÁS ALARMAS DE FALLO EN LOGBOOK (SIN OPC)
# ---------------------------------------------------------
print("\n=== 3. TOP 25 OBJETOS CON MÁS 'STORING' EN LOGBOOK (EXCLUYENDO OPC) ===")
df_top_stor = duckdb.query(f"""
    SELECT zone, systeem, object, melding, COUNT(*) as num_komt
    FROM '{log_path}'
    WHERE NOT tag_dubbel
      AND lower(richting) = 'komt'
      AND (melding ILIKE '%storing%' OR klasse = 'Storing' OR melding ILIKE '%Test niet geslaagd%')
      AND melding NOT ILIKE '%OPC%'
    GROUP BY ALL
    ORDER BY num_komt DESC
    LIMIT 25
""").df()
print(df_top_stor.to_string())

# ---------------------------------------------------------
# 4. CRUCE DIRECTO: LOS 27 RVOs (JUN-OCT) VS SEÑALES EN LOGBOOK
# ---------------------------------------------------------
print("\n=== 4. CRUCE DE RVOs (JUN-OCT 2026) CON SEÑALES PREVIAS EN LOGBOOK ===")
rvo_psi = df_rvo[df_rvo["En_Periodo_PSI"]].sort_values("Timestamp_Inicio").copy()

# Guardar tablas procesadas
df_rvo.to_csv("outputs/rvo_45_clasificados.csv", index=False, encoding="utf-8-sig")
if not df_ep.empty:
    df_ep.to_csv("outputs/episodios_disponibilidad.csv", index=False, encoding="utf-8-sig")
df_top_stor.to_csv("outputs/top_storingen_logbook.csv", index=False, encoding="utf-8-sig")
