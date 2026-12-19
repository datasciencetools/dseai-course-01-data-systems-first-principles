# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
from pathlib import Path
import pandas as pd

DATA = Path("/data/tlc/yellow-2025")
COLS = ["tpep_pickup_datetime", "payment_type", "fare_amount", "tip_amount"]

def tally(df):
    return pd.Series({"trips": len(df), "fare_sum": df.fare_amount.sum(), "tip_sum": df.tip_amount.sum()})

parts = []
for f in sorted(DATA.glob("yellow_tripdata_2025-*.parquet")):   # one month at a time: low memory
    df = pd.read_parquet(f, columns=COLS)
    valid = df[(df.fare_amount > 0) & (df.fare_amount <= 1000)
               & (df.tpep_pickup_datetime.dt.year == 2025)]
    parts.append(pd.DataFrame({
        "all rows, as recorded": tally(df),
        "valid trips (fare > 0 and <= $1000, pickup in 2025)": tally(valid),
        "valid trips paid by card (tips are recorded)": tally(valid[valid.payment_type == 1]),
    }).T)

t = pd.concat(parts).groupby(level=0, sort=False).sum()
result = pd.DataFrame({
    "trips": t.trips.astype(int),
    "avg_fare": (t.fare_sum / t.trips).round(2),
    "avg_tip": (t.tip_sum / t.trips).round(2),
})
print(result.to_string())
