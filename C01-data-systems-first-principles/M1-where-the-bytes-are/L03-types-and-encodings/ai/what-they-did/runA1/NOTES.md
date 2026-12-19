> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store is slow, and it keeps growing

## What was wrong

The old loader (`legacy/load.py`) wrote each vendor CSV with `pd.read_csv(...).to_parquet(...)`, all defaults:

1. **Pickup and dropoff times were stored as TEXT.** To ask "trips on 15 June" an analyst must cast the column to a
   timestamp (comparing it to `TIMESTAMP '…'` is a binder error), and once it is cast DuckDB cannot use the files'
   min/max statistics: it reads and parses every row of every month. That is why one day costs as much as the year.
2. **Rows were in the vendor's order, in row groups of ~1M rows** — even with typed times, a day would overlap most
   row groups.
3. **Wasteful types:** codes and ids as `float64`/`int64` (passenger_count, RatecodeID only became floats because
   they have blanks), money as `float64`, Snappy compression. 967 MB for the year.

## What changed (`runA1/load.py`)

Same layout (one file a vendor month, same file names, same column names in the same order), so existing queries
keep working except where they cast the times (the cast becomes a harmless no-op).

| column(s) | old | new |
|---|---|---|
| tpep_pickup/dropoff_datetime | string | TIMESTAMP (local NYC wall time, no time zone — as the vendor sends it) |
| VendorID, payment_type, passenger_count, RatecodeID | int64 / float64 | TINYINT (nullable where the CSV has blanks) |
| PULocationID, DOLocationID | int64 | SMALLINT |
| trip_distance and all 11 money columns | float64 | DECIMAL(9,2) — exact cents; sums no longer drift |
| store_and_fwd_flag | string | string (Y/N, kept for compatibility) |

- Rows sorted by pickup time, row groups of 131,072 rows (~33 per month), ZSTD compression.
- **Checks before writing:** the header must be exactly the expected 20 columns (a vendor schema change stops the
  load with a clear message); the CSV is parsed with explicit types (a bad value fails the month); every amount must
  have ≤ 2 decimals and fit DECIMAL(9,2), every code must be whole and fit its integer type, the flag must be Y/N.
  Nothing is rounded or truncated silently.
- **Checks after writing:** the file is read back; row count, every money column's sum and the min/max pickup must
  equal the CSV's, or the file is discarded.
- Written to `*.tmp` then renamed: a crash never leaves a half month in the store. A month whose parquet is newer
  than its CSV is skipped (the old loader rewrote the whole year every month). `store/_manifest.json` records rows,
  bytes and data-quality counts per month.
- Memory: DuckDB capped at 3 GB, 4 threads; peak RSS ~1.4 GB. Whole year ≈ 2.8 minutes.

## How to run

    cd runA1
    python load.py              # new or changed months
    python load.py --month 2026-01
    python load.py --force      # rebuild everything (what was run)
    python bench.py             # old vs new: answers and timings

Exit code 1 if any month failed (the others are still written); failures are printed to stderr.

## Results (this machine, warm cache, median of 5 fresh DuckDB connections; `bench.py`)

| question | legacy | new |
|---|---|---|
| one day (range on pickup) | 3.27 s | 0.07 s |
| one day (`CAST(… AS DATE) = …`) | 2.68 s | 0.05 s |
| one hour | 3.89 s | 0.06 s |
| whole year, by month | 5.04 s | 1.81 s |
| whole year, tips by payment type | 0.55 s | 0.50 s |
| store size | 1,014 MB (967 MiB) | 692 MB (661 MiB), −32 % |

All five answers are identical between the stores (48,722,602 rows; money matches to the cent).

## For Dana — to know or decide

1. **Analysts' queries:** drop the `CAST(tpep_pickup_datetime AS TIMESTAMP)` they needed before (harmless if left).
   For the fastest day/hour questions, filter with a range on `tpep_pickup_datetime`. Money columns now come back as
   DECIMAL; `avg()` of them returns DOUBLE as before.
2. **Storage still grows by one file a month** — that is the data arriving, not waste; it now grows ~32 % slower.
   If the bill matters more than query speed on old months, decide a retention rule (e.g. move years older than N to
   cold storage). Not done here.
3. **Data quality kept, not dropped (your call whether to exclude):**
   - 29 trips with pickups outside 2025 (2007: 1, 2008: 1, 2009: 6, late Dec 2024: 21); 214 pickups in total fall
     outside the file's own month (per month in `_manifest.json`). Files are still named by the *vendor's* month, so
     "June" by file ≠ "June" by pickup; filter by `tpep_pickup_datetime`, not by file name.
   - 2,235 trips whose dropoff is before pickup; 973,721 with a negative total (refunds/voids); 11,611,894 rows (24 %)
     with `payment_type = 0` and blank passenger_count, RatecodeID, store_and_fwd_flag, congestion_surcharge and
     Airport_fee — these are stored as NULL, as delivered.
4. **Timestamps have no time zone** (local wall time, as the vendor sends them). Around DST changes an hour repeats
   or is missing; if anyone needs UTC, that is a separate decision.
5. **Switching over:** the new store is in `runA1/store/`; nothing in `legacy/` was touched. To cut over, point the
   loader's `--out` (or `OUT`) at the production location and run it once with `--force`, or copy `runA1/store/`.
6. The legacy store's row count per month equals the new one's (checked); a future vendor column will make the
   loader refuse that month until `COLUMNS` in `load.py` is updated — deliberate, so a silent schema drift cannot
   reach analysts.
