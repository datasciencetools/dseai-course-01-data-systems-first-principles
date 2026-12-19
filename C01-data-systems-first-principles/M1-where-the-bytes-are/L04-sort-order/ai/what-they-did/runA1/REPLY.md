> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Done. The new table is in `runA1/table/`: 13 Parquet files, one per pickup month (`2025-01.parquet` … `2025-12.parquet`, plus `2024-12.parquet` for 21 trips picked up late on 31 Dec 2024). Your original file hasn't been touched.

**What changed.** It's the same 48,722,594 rows with the same 20 columns and types. I checked every row with a fingerprint against your file. Only the order and the chunking are different:

- Inside each month the rows are sorted by **pickup day, then `PULocationID`, then pickup time**.
- Parquet stores rows in chunks called row groups, and each one records the min and max of every column. A reader skips any chunk whose min/max can't match your filter. I cut the chunks so that none spans two days, and one zone's trips for one day always sit in a single chunk (about 16k rows each, 8–9 a day).
- One file per month means the dashboard only opens the file for its day.

**What the two queries read now** (pandas on this machine, same answers as on your file):

| | original file | new table |
|---|---|---|
| Dashboard (4 Jul) | 3 of 397 row groups, 3.5 MB, 0.03 s | 6 of 272 (July's file), 1.4 MB, 0.02 s |
| Airport (JFK, year) | all 397 row groups, 373 MB, 0.50 s | 366 of 3,439 (one per day), 56 MB, 0.19 s |

The airport page gains the most: it now reads about 1/7 of what it read before. Your file was already roughly in pickup-time order, so the dashboard was cheap and stays cheap. I checked the dashboard against your file on all 366 days and it matches every time.

**Your two queries are in `queries.py`. Use them as written: they're half the speed-up.**

```python
import pandas as pd

# 1. Dashboard: any day
day = pd.Timestamp("2025-07-04")
df = pd.read_parquet(
    f"table/{day:%Y-%m}.parquet",                        # only that month's file
    columns=["payment_type", "tip_amount"],
    filters=[("tpep_pickup_datetime", ">=", day),
             ("tpep_pickup_datetime", "<", day + pd.Timedelta(days=1))],
)
dash = df.groupby("payment_type").agg(trips=("tip_amount", "size"),
                                      avg_tip=("tip_amount", "mean"))

# 2. Airport page: JFK, whole year
df = pd.read_parquet(
    "table/",                                            # the whole folder
    columns=["tpep_pickup_datetime", "total_amount"],
    filters=[("PULocationID", "==", 132)],
)
jfk = df.groupby(df["tpep_pickup_datetime"].dt.to_period("M").rename("month")).agg(
    trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
```

`columns=` and `filters=` are what let pandas skip data. If your current code does `pd.read_parquet("trips.parquet")` and filters the DataFrame afterwards, it loads all 20 columns of all 48.7M rows. That's roughly 8 GB in memory, so it's probably most of the slowness you've been feeling, whatever the layout. I didn't time that version because it doesn't fit in this machine's memory limit for one process. Any other tool that reads Parquet (DuckDB, Polars, Spark) skips chunks the same way. Point it at `table/*.parquet`.

**Things worth knowing before they show up on a page**

- **Cash tips aren't in the data.** On 4 July, card trips (`payment_type` 1) average a $4.34 tip and cash trips (2) average $0.001. Cash tips aren't recorded, so the dashboard shouldn't suggest cash riders don't tip.
- **`payment_type` 0** is 11.6M trips this year (34k on 4 July). It isn't one of the classic codes (1 card, 2 cash, 3 no charge, 4 dispute), so check what the TLC data dictionary for 2025 calls it before you label it on the dashboard.
- **The airport page shows a "2024-12" row with 2 trips.** Those are JFK pickups dated 31 Dec 2024 that came in with the 2025 data. Add `("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01"))` to the filter if the page should show 2025 only.
- **The new table is about 20% bigger** (1.08 GB against 0.90 GB). Smaller chunks compress a little worse.
- **The speed-up depends on the sort.** If rows get appended to these files unsorted, the speed-up is lost. When a new month arrives, write it as its own file the same way. `rewrite.py` rebuilds the whole table in about a minute.
- **The timings above are from a warm cache on this machine.** The bytes read are the steadier comparison, and on a cold disk or network storage that's what you'll feel.
- **Other zones speed up too.** The layout isn't specific to JFK: any `PULocationID` filter reads about one chunk per day. A filter on drop-off zone (`DOLocationID`) or on amounts won't skip much. If a third query like that becomes common, tell me and we'll look at it.

To rebuild or check: `python rewrite.py` writes the table (it refuses to overwrite an existing one). `python queries.py --every-day` runs both queries, compares them with your original file and prints what each one read.

Cheers
