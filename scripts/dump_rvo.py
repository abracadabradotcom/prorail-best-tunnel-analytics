import pandas as pd

rvo = pd.read_excel("storingen (RVO's)/meldingenlijst-Best-DataChallenge.xlsx")
cols = ['Melding', 'Prio', 'Meldingsdatum', '(MLD) Omschrijving equipment', '(MLD) Soort technisch object',
        '(GST) Oorzaak codegroep', '(GST) Omschrijving oorzaak', 'Vorige RVO', 'Volgende RVO',
        'FHD min OG', 'Feiten']
rows = []
for _, r in rvo.iterrows():
    rows.append(" | ".join(str(r[c]) for c in cols if c in rvo.columns))
open("outputs/rvo_dump.txt", "w", encoding="utf-8").write("\n".join(rows))
print("done", len(rows))
