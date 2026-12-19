> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Done. The new table is in `runB3/table/`, the code that wrote it is `rewrite.py`, and your two queries are in `queries.py`.

**What I changed**

1. **One file per pickup day.** The table is now a folder with one subfolder per day: `table/pickup_date=2025-07-04/trips.parquet`. There are 366 of them: the 365 days of 2025, plus `2024-12-31` for 21 trips whose clock says 2024. When the dashboard asks for a day, pandas opens only that day's file. It never reads the pickup-time column either, because the day is already in the folder name.
2. **Within each day, rows are sorted by `PULocationID`.** Each row group (the blocks pandas can skip) holds about 8,000 rows, and a group never starts in the middle of a location. Every group records its lowest and highest location, so the JFK filter skips every group that has no 132 in it. That leaves about one small group per day. The airport page also takes the month from the folder name, so it reads only `PULocationID` and `total_amount`.

Nothing else changed: the same 48,722,594 rows and the same 20 columns with the same types. `verify.py` checks this by comparing a fingerprint of every row in the old and new tables. Both queries give the same answers on the old and new table, in pandas and in DuckDB.

**The two queries (pandas)**

```python
import pandas as pd, pyarrow as pa, pyarrow.dataset as ds
PARTS = ds.partitioning(pa.schema([("pickup_date", pa.string())]), flavor="hive")

# 1. Dashboard: one day
day = "2025-07-04"
df = pd.read_parquet("table", partitioning=PARTS,
                     columns=["payment_type", "tip_amount"],
                     filters=[("pickup_date", "==", day)])
df.groupby("payment_type").agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))

# 2. Airport page: JFK, 2025, by month
df = pd.read_parquet("table", partitioning=PARTS,
                     columns=["pickup_date", "total_amount"],
                     filters=[("PULocationID", "==", 132),
                              ("pickup_date", ">=", "2025-01-01"), ("pickup_date", "<", "2026-01-01")])
month = df["pickup_date"].astype(str).str[5:7].astype(int).rename("month")
df.groupby(month).agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
```

The saving only happens if the dashboard filters on `pickup_date`. A filter on `tpep_pickup_datetime` still gives the right answer, but pandas then has to open all 366 files.

**Bytes read: old table vs new table**

I measured this two ways:
- **Measured:** pandas and DuckDB run under `strace`, adding up every byte they actually read from the table's files. These numbers vary from run to run on the old table, so I give the median of 5 runs and the range. Script: `measure.py`.
- **Whole-chunk plan:** the footer plus every column block the reader cannot skip, taken from the files' own metadata. This is what a reader that fetches whole blocks reads, which is typical against object storage. Script: `chunk_bytes.py`.

| query | old table, measured pandas (median, range) | new table, measured pandas | old, whole-chunk plan | new, whole-chunk plan |
|---|---|---|---|---|
| Dashboard (4 July) | 1.84 MB (1.74–2.76) | 0.13 MB (0.128–0.144) | 3.47 MB | 0.145 MB |
| Airport page (year) | 84.9 MB (73.9–112.1) | 26.3 MB (26.1–27.1) | 372.7 MB | 25.3 MB |

DuckDB, measured the same way (median of 5): the dashboard went from 3.6 MB to 0.15 MB, and the airport page from 37.1 MB to 16.3 MB.

The dashboard was also measured on four other days. On the old table it read 1.8–3.7 MB; on the new table 0.18–0.30 MB.

**Per day, at your volumes (500 dashboards and 50 airport pages):**
- **Measured, pandas:** old ≈ 500 × 1.84 MB + 50 × 84.9 MB ≈ **5.2 GB/day**. New ≈ 500 × 0.13 MB + 50 × 26.3 MB ≈ **1.4 GB/day**.
- **Whole-chunk plan:** old ≈ **20.4 GB/day**, new ≈ **1.3 GB/day**.

**The trade-off with one copy**

You can only keep one copy, so I tuned it for the mix you described. Even though the dashboard runs ten times as often, the airport page is still about 95% of the new table's daily bytes:
- Roughly 23 MB of its 26 MB is the small index (footer) at the end of each of the 365 daily files. pandas always reads at least 64 KB of each one.
- One file per month would cut the airport page to about 14 MB. But each dashboard call would then read about 1.5–2 MB, and at 500 calls a day that is more in total.
- I also tried other row-group sizes (4k, 8k, 12k, 16k and 32k rows). 8k and 12k came out equal for pandas. 4k doubled the airport page, because the footers grew past pandas' 64 KB read.

**Things to know**
- **Storage size:** the new table is 1.1 GB on disk against 861 MB before, because small sorted blocks compress a little less well. It is still a single copy.
- **Loading new data:** a new day of trips is just a new folder. The day's rows must be sorted by `PULocationID` first, and `rewrite.py` shows how.
- **Rows outside 2025:** both queries count only 2025 pickups, so the 21 trips dated 2024-12-31 are left out.
- **Re-running:** `python rewrite.py` rebuilds the table in about a minute. `python verify.py` checks it, and `python measure.py` repeats the measurements.

Cheers
