> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Done. The new table is `runA3/table/trips.parquet`: the same 48,722,594 trips, the same 20 columns and types (checked: row count and column sums match the original). The only change is the order of the rows and where the row groups are cut. `rewrite.py` is the code that wrote it; `queries.py` has your two queries.

**What changed.** Parquet stores the file in row groups and keeps a min and max of every column for each one. A reader that is handed a filter skips any row group whose min/max can't match. The original is in arrival order, which is roughly time order. That already suits the dashboard, but JFK trips are scattered through every row group, so the airport query had to read all of them. The new file is sorted by **pickup week, then pickup zone, then pickup time**, with row groups that never cross a week (405 groups, about the same as the original's 397). Within each week, JFK's ~40k trips now sit together in one or two row groups.

**Measured on this machine** (pandas, warm cache, 4 July for the dashboard):

| | original | new |
|---|---|---|
| Dashboard: row groups read / MB | 3 of 397 / 2.5 MB | 5 of 405 / 5.2 MB |
| Dashboard: time | ~20 ms | ~21 ms |
| Airport: row groups read / MB | 397 of 397 / 372 MB | 79 of 405 / 82 MB |
| Airport: time | ~265 ms | ~91 ms |

So the airport page reads about 4.5x less and runs about 3x faster. The dashboard reads a bit more than before (a day now sits inside its week's row groups), but it stays at about 20 ms. Both queries return identical answers on the old and new files.

**The part that matters most is in the queries, not the file:** pass `columns=` and `filters=` to `pd.read_parquet`. If you load the columns and then filter in pandas, every row gets read whatever the layout. On the original file that took 0.9 s for the dashboard and 0.5 s for the airport, against ~20 ms and ~90 ms with filters.

```python
import pandas as pd
PATH = ".../runA3/table/trips.parquet"

# 1. Dashboard: one day, by pickup time
day = pd.Timestamp("2025-07-04")
df = pd.read_parquet(PATH, columns=["payment_type", "tip_amount"],
                     filters=[("tpep_pickup_datetime", ">=", day),
                              ("tpep_pickup_datetime", "<", day + pd.Timedelta(days=1))])
dash = df.groupby("payment_type").agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))

# 2. Airport: JFK pickups, 2025, by month
df = pd.read_parquet(PATH, columns=["tpep_pickup_datetime", "total_amount"],
                     filters=[("PULocationID", "==", 132),
                              ("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01")),
                              ("tpep_pickup_datetime", "<", pd.Timestamp("2026-01-01"))])
jfk = (df.groupby(df["tpep_pickup_datetime"].dt.month.rename("month"))
         .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean")))
```

**Trade-offs you should know about:**
- The new file is 1,093 MB, up from 902 MB. Sorting by zone inside each week leaves the timestamps less ordered, so they compress less well.
- I tried other layouts too (bench script: `exp/bench2.py`):
  - **Day, then zone, with small row groups.** Reads the fewest bytes for both queries (0.9 MB and 65 MB), but in pandas it was *slower*: 3,157 row groups give a 7.7 MB footer to parse on every read, and the dashboard went to ~200 ms.
  - **Month, then zone.** Cuts JFK to 35 MB, but the dashboard then reads ~36 MB (12x the original).
  - Week-then-zone was the only layout that helped the airport page without slowing the dashboard.
- The timings are with the file already in memory. From a cold disk or network storage, the bytes column is the better guide, and the airport saving should show even more.
- Any other filter on the time or the zone also benefits. Filters on other columns (say `DOLocationID`) gain nothing from this order.
- If the airport page only ever shows this one 12-row result, caching it would beat any file layout.

**Things I noticed in the data, worth checking on the dashboard:**
- 21 trips have a pickup on 2024-12-31. The airport query's year filter leaves them out.
- `payment_type` 0 covers 11.6M trips (24%). On 4 July its average tip is $0.17, against $4.34 for card.
- The average tip for cash (type 2) is ~$0.00 because cash tips aren't recorded. That figure on the dashboard says nothing about how cash customers tip.
- `total_amount` includes negative rows (refunds and corrections, down to −$865), and they pull the airport averages down slightly.

To rebuild the table when new data arrives: `python rewrite.py <source.parquet> <dest.parquet>` (about 40 s, peak ~2.7 GB of memory).
