> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The new table is ready in `runB2/table/`. It holds the same 48,722,594 trips and the same 20 columns, with the same
types and values (checked row by row). On a normal day of use it reads about **12× fewer bytes** than the current
file.

**Bytes read per query (every byte the reader pulls from storage, footers included):**

| | current table | new table |
|---|---:|---:|
| 1. Dashboard, 4 July 2025 | 3,536,515 (3.5 MB) | **186,871 (0.19 MB)** |
| 1. Dashboard, mean of all 365 days (max) | 4,239,717 (5,723,209) | **272,938 (345,143)** |
| 2. Airport page, JFK, 2025 | 372,772,177 (373 MB) | **30,679,095 (31 MB)** |
| A day of use (500 dashboards + 50 airport pages) | ~20.8 GB | **~1.7 GB** |

**What I changed.** The table is now one folder per pickup day (`pickup_date=2025-07-04/`). Inside each day, the rows
are sorted by pickup location and stored in blocks of about 8,000 trips. Each block records which location ids it
holds.
- The dashboard opens only its day's small file. It reads just `payment_type` and `tip_amount`, and doesn't even need
  to read the pickup timestamps.
- The airport page skips every block that can't contain JFK.

**The one-copy question.** Despite running 10× less often, the airport page was about 90% of today's bill: it reads
the whole year every time (373 MB × 50 runs, against 4 MB × 500). That's why I didn't sort the table purely for the
dashboard. A layout sorted by time only gets the dashboard just as low (0.24 MB) but leaves the airport page at
115 MB, about 5.9 GB a day. Sorting by location first would do the reverse: every dashboard would read the whole
year. Day first, then location, serves both. I tried about 20 variants; this one is within 3% of the cheapest. The
numbers are in `MEASUREMENTS.md`.

**The two queries (pandas):**

```python
import pandas as pd

TABLE = "/work/trial/runB2/table"

# 1. Dashboard: one day (by pickup time), trips and average tip per payment type
day = "2025-07-04"
df = pd.read_parquet(TABLE, columns=["payment_type", "tip_amount"],
                     filters=[("pickup_date", "==", day)])
dashboard = (df.groupby("payment_type")
               .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean")))

# 2. Airport page: JFK pickups (PULocationID 132) in 2025, trips and average total_amount per month
df = pd.read_parquet(TABLE, columns=["pickup_date", "total_amount"],
                     filters=[("PULocationID", "==", 132),
                              ("pickup_date", ">=", "2025-01-01"), ("pickup_date", "<=", "2025-12-31")])
month = df["pickup_date"].astype(str).str[5:7].astype(int).rename("month")
airport = (df.groupby(month)
             .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean")))
```

The same two queries are in `queries.py` as `dashboard(day)` and `airport(location, year)`. Running
`python queries.py` prints both results next to the old table's, with the bytes each one read. For 4 July and for
JFK, the answers match the current table exactly. I checked the dashboard on all 366 days, and both queries against
DuckDB as well.

**Please keep in mind:**
- **Filter the day on `pickup_date`** (a `'YYYY-MM-DD'` string; pandas returns it as a category). Filtering on
  `tpep_pickup_datetime` still gives the right answer, but it opens every day's file and reads about 24.5 MB instead
  of 0.19 MB.
- **Other locations work the same way.** For LaGuardia (138), change the id: 31 MB instead of 373 MB.
- **The 21 trips stamped 31 Dec 2024** are kept in their own folder, as they were in the file. Neither query counts
  them.
- **Requests and file count.** If the new storage also charges per request: the dashboard makes about 27 small reads,
  and the airport page about 1,100, roughly what it makes today. The table is 366 files of about 2.7 MB each (961 MB
  in total, against 902 MB now).
- **New or late data.** New data must go in with the same layout. A late trip for a past day means rewriting that
  day's file only. `rewrite.py` rebuilds the whole table in about 70 s.
- **DuckDB users** can read the table as `read_parquet('table/*/*.parquet', hive_partitioning=true)`.

The code: `rewrite.py` (writes and checks the table), `queries.py`, `verify.py` (the checks), `measure.py` and
`countingfs.py` (the byte counting).
