> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Done. The new table is in `runB1/table/` — the same 48,722,594 trips and the same 20 columns with the same
values (checked row by row with a hash of every row, and the schema), just laid out differently. It is 917 MB
against 902 MB now, so storage barely changes.

## What I changed, and why

**The surprise first:** the airport page, not the dashboard, is your bill. Today a dashboard query reads 3.5 MB
(the file is already roughly in pickup-time order as it arrived, so a one-day filter skips most of it), but the
airport query reads 373 MB, because JFK trips are scattered through every one of the file's 397 blocks. At
500 + 50 runs a day that's 1.8 GB for the dashboard against 18.6 GB for the airport page. So the layout had to fix
the airport page without making the dashboard worse.

The new layout:

1. **One file per pickup day** (`table/pickup_date=2025-07-04/part-0.parquet`, 366 folders). The dashboard opens
   one small file. The day (and the month) come from the folder name, so neither query reads the pickup
   timestamp column, which was the biggest column either query needed.
2. **Inside each day, rows are sorted by pickup zone, then payment type, then pickup time**, and stored in blocks
   of 8,192 rows. Each block records its min and max zone, so the airport query reads only the one or two blocks a
   day that hold zone 132 and skips the rest. Sorting on payment type next means the two dashboard columns
   compress to almost nothing.

I tried blocks of 4k, 8k, 16k and 32k rows. 8k read the least in total. Smaller blocks make each file's index bigger
than what pandas reads anyway, so 4k came out worse.

## Bytes read, measured

I counted every byte pandas (pyarrow) actually pulled from disk, including the file footers:

| query                          | current table | new table | less |
|--------------------------------|--------------:|----------:|-----:|
| dashboard (4 July 2025)        | 3,536,515     | 148,670   | 24×  |
| airport page (JFK, all 2025)   | 372,772,177   | 37,321,115| 10×  |
| **a day: 500 + 50 runs**       | **20.41 GB**  | **1.94 GB** | 10.5× |

As a cross-check, DuckDB on the same files (bytes counted by the OS) gave 3.73 MB → 0.16 MB for the dashboard
and 791 MB → 35 MB for the airport page. Both queries return exactly the same results on both tables.

Two notes on those numbers:
- About 24 MB of the airport page's 37 MB is pandas reading the last 64 KB of each of the 366 files to find
  their footers (it always reads at least that much). If you want to go further, grouping days into weekly
  files should bring the daily total to roughly 1.5 GB. That's an estimate from the measured sizes, not
  measured. The cost is that the dashboard query also has to filter on the week, so I kept it simple.
- If you query the table without `columns=` and `filters=`, pandas reads all of it (902 MB today, 917 MB new)
  whatever the layout. The two queries below always pass both.

## The two queries (pandas)

```python
import pandas as pd
TABLE = "/work/trial/runB1/table"

# 1. Dashboard: trips and average tip by payment type, for one pickup day
def dashboard(day):                      # day = "2025-07-04"
    df = pd.read_parquet(TABLE, columns=["payment_type", "tip_amount"],
                         filters=[("pickup_date", "=", day)])
    return (df.groupby("payment_type")["tip_amount"]
              .agg(trips="size", avg_tip="mean").reset_index())

# 2. Airport page: JFK pickups, trips and average total_amount by month, 2025
def airport(location=132, year="2025"):
    df = pd.read_parquet(TABLE, columns=["pickup_date", "total_amount"],
                         filters=[("PULocationID", "=", location),
                                  ("pickup_date", ">=", f"{year}-01-01"),
                                  ("pickup_date", "<=", f"{year}-12-31")])
    month = df["pickup_date"].astype(str).str[:7].rename("month")
    return (df.groupby(month)["total_amount"]
              .agg(trips="size", avg_total="mean").reset_index())
```

The day is written as text, `"YYYY-MM-DD"`. The airport query works for any zone, so LaGuardia (138) gets the
same benefit.

## Things worth knowing about the data (I didn't change any of it)

- 21 trips have a pickup on 2024-12-31. They have their own folder, and the airport query leaves them out with
  its year filter, the same as it would on the current table.
- Payment type 0 is 11.6 million trips, 24% of the year, and they appear in the dashboard as their own row.
  Cash trips (type 2) show an average tip of about $0 because cash tips aren't recorded, not because nobody tips.
- One thing to check with whoever runs the new storage: if it also charges per request, the airport page now
  opens 366 files instead of 1.

## To rebuild or re-measure

`rewrite.py` rewrites the table (about 1.5 minutes) and checks it against the source. `queries.py` runs both
queries on both tables with the byte counter. `duck_bytes.py` is the DuckDB cross-check. Their output is in
`rewrite.log`, `verify.log`, `queries.log` and `duck_bytes.log`.

Cheers
