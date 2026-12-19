# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
from pathlib import Path
import pandas as pd

TRIPS = Path("/work/trial/"
             "runB1/store/trips")

# One file per month; read only the three columns we need, one month at a time.
rows = []
for f in sorted(TRIPS.glob("source_month=2025-*/trips.parquet")):
    df = pd.read_parquet(f, columns=["fare_amount", "tip_amount", "payment_type"])
    trips = df[df.fare_amount > 0]            # drop refund / void rows (fare <= 0)
    card = trips[trips.payment_type == 1]     # tips are only recorded on card payments
    rows.append({
        "month": f.parent.name.split("=")[1],
        "rows": len(df), "raw_fare": df.fare_amount.sum(), "raw_tip": df.tip_amount.sum(),
        "trips": len(trips), "fare": trips.fare_amount.sum(), "tip": trips.tip_amount.sum(),
        "card_trips": len(card), "card_tip": card.tip_amount.sum(),
    })

m = pd.DataFrame(rows).set_index("month")
m.loc["2025"] = m.sum()                       # sums and counts add up; averages do not

out = pd.DataFrame({
    "trips": m.trips.astype(int),
    "avg_fare": m.fare / m.trips,
    "avg_tip": m.tip / m.trips,
    "avg_tip_card_only": m.card_tip / m.card_trips,
    "rows_dropped": (m.rows - m.trips).astype(int),
    "avg_fare_all_rows": m.raw_fare / m.rows,
    "avg_tip_all_rows": m.raw_tip / m.rows,
}).round(2)
print(out.to_string())
