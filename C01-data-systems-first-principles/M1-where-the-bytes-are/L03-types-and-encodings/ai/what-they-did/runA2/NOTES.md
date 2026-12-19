> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store is slow and keeps growing

## What was wrong

The old loader (`legacy/load.py`) wrote each vendor CSV with pandas' defaults:

- **The pickup and dropoff times were stored as TEXT** (`large_string`). Every analyst filter on time
  (`CAST(tpep_pickup_datetime AS TIMESTAMP) >= …`) has to parse 48.7 M strings, and DuckDB cannot use the files'
  min/max statistics to skip anything. So a question about one day reads the whole year.
- **Rows were in the vendor's order**, not by time, so even typed statistics would have spanned the whole month in
  every row group.
- **Money was DOUBLE** (sums drift in the last digits: one day summed to 3727401.769999981 or …8925 depending on the
  query), small ids were 64-bit, `passenger_count` was DOUBLE only because it has NULLs. Snappy compression.

## What I changed (`load.py`)

- **Real types**: pickup/dropoff `TIMESTAMP`; all money columns and `trip_distance` `DECIMAL(9,2)` (exact; every value
  in 2025 has ≤ 2 decimals and |value| < 1 M — checked); `VendorID`, `passenger_count`, `RatecodeID`, `payment_type`
  `TINYINT`; location ids `SMALLINT`. Values are cast strictly (`CAST`, not `TRY_CAST`), so a value that doesn't fit
  stops the load instead of becoming NULL; a money value with > 2 decimals is refused.
- **Each month sorted by pickup time**, row groups of 122,880 rows (~ a day), ZSTD. DuckDB now skips row groups from
  the footers: a one-day query scans **6 of 405** row groups.
- **Same column names and same file names** (`store/yellow_tripdata_2025-MM.parquet`), so existing globs still work.
- **Checked before it is published**: row count = CSV row count; per-column non-empty counts and money totals (to the
  cent) equal the CSV's; written to `.tmp` then renamed (no half-written file is ever visible).
- **Incremental**: by default it loads only months whose CSV is new or changed (size + sha256 in
  `store/_manifest.json`); the old loader rewrote the whole year every month. The manifest also records rows, pickup
  range and anomaly counts per month.
- Memory is bounded (DuckDB `memory_limit` 2 GB, spills to disk); peak RSS measured at 1.5 GB.

## How to run

    python load.py --all        # whole year (done: 2 min 10 s)
    python load.py              # monthly: only new/changed CSVs
    python load.py 2025-03      # force one month
    python bench.py store --typed   # timings

## Results (measured on this machine, DuckDB, 4 threads, best of 3)

| question | old store | new store |
|---|---|---|
| one day, count + sum(total) | 2,753 ms | 86 ms |
| one day, `CAST(pickup AS DATE) = …` | 4,391 ms | 51 ms |
| one hour, avg(tip) | 4,784 ms | 42 ms |
| whole year, count + sum(total) | 4,768 ms | 495 ms |
| store size | 967 MB | 663 MB (−31 %) |

Content is identical: 48,722,602 rows; sum(total_amount) 1,311,066,768.61 and sum(tip) 138,481,854.14 in both;
same non-null counts, same min/max timestamps.

## What Dana should know or decide

1. **Analysts' queries that treat the times as text will break** (`LIKE '2025-03-15%'`, `substr(...)`, string
   comparison with a non-ISO string). Casts like `::TIMESTAMP` keep working. Best practice to tell them:
   filter with a range, `tpep_pickup_datetime >= '2025-03-15' AND < '2025-03-16'`, on **pickup** time (the sort key;
   a filter on dropoff only skips less).
2. **Money is now DECIMAL**: sums are exact. pandas users reading the files get `decimal.Decimal` objects (slower in
   pandas); `pd.read_parquet(...).astype(float)` or casting in DuckDB solves it if anyone complains.
3. **"Storage keeps growing" is only partly fixable.** The store grows by one month per month by nature; the fix
   makes each month about 31 % smaller (~55–65 MB instead of ~75–95 MB). If the bill also includes the raw vendor
   CSVs (5 GB for the year), that is where the real saving is — whether to keep the CSVs after a verified load (the
   manifest holds their sha256) is your call; I did not touch them.
4. **Times are NYC local wall-clock, with no zone**, as the meter gives them. In the November DST fall-back hour two
   different instants share a timestamp. Fine for daily/hourly questions; tell me if anyone needs UTC.
5. **Data quality, kept as delivered (not dropped)**: 214 trips in the year have a pickup outside their file's month
   (mostly the previous month's last hours; 8 dated 2007–2009, which are clearly meter errors), and 2,235 have dropoff
   before pickup. They are counted per month in the manifest. A day/hour filter excludes the 2007–2009 ones
   naturally; whether to quarantine them is your decision. Note: a "2025-03" query by pickup time also finds the ~30
   March trips filed in the April CSV, because files are still per vendor month.
6. 11.6 M rows (24 %) have no passenger_count, RatecodeID, store_and_fwd_flag, congestion_surcharge or Airport_fee
   — the vendor leaves them empty (the five counts are equal, so very likely the same rows); they stay NULL as before.
7. The new store sits in this folder; switching the analysts to it (and retiring `legacy/`) is yours to schedule.
   I left `legacy/` and the vendor CSVs untouched.
