# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
from pathlib import Path
import pandas as pd

DATA = Path("/data/tlc/yellow-2025")
COLS = ["fare_amount", "tip_amount", "payment_type"]   # read only what we need

rows = []
for f in sorted(DATA.glob("yellow_tripdata_2025-*.parquet")):
    df = pd.read_parquet(f, columns=COLS)
    pos = df[df.fare_amount > 0]                        # drops refunds/voids/zero fares
    card = pos[pos.payment_type == 1]                   # tips are only recorded on card trips
    rows.append({
        "month": f.stem[-7:],
        "rows": len(df), "fare_sum": df.fare_amount.sum(), "tip_sum": df.tip_amount.sum(),
        "rows_pos": len(pos), "fare_sum_pos": pos.fare_amount.sum(), "tip_sum_pos": pos.tip_amount.sum(),
        "rows_card": len(card), "tip_sum_card": card.tip_amount.sum(),
        "fare_max": df.fare_amount.max(),
    })
m = pd.DataFrame(rows).set_index("month")
t = m.sum()

print(f"files: {len(m)}   rows: {int(t.rows):,}")
print(f"ALL ROWS              avg fare ${t.fare_sum / t.rows:.2f}   avg tip ${t.tip_sum / t.rows:.2f}")
print(f"FARE > 0 ({t.rows_pos / t.rows:.1%} of rows) avg fare ${t.fare_sum_pos / t.rows_pos:.2f}   avg tip ${t.tip_sum_pos / t.rows_pos:.2f}")
print(f"  ...card trips only ({t.rows_card / t.rows:.1%} of rows)          avg tip ${t.tip_sum_card / t.rows_card:.2f}")

by_month = pd.DataFrame({
    "rows": m.rows,
    "pct_fare<=0": (100 * (1 - m.rows_pos / m.rows)).round(1),
    "avg_fare_all": (m.fare_sum / m.rows).round(2),
    "avg_fare_pos": (m.fare_sum_pos / m.rows_pos).round(2),
    "avg_tip_all": (m.tip_sum / m.rows).round(2),
    "max_fare": m.fare_max,
})
print(by_month.to_string())
