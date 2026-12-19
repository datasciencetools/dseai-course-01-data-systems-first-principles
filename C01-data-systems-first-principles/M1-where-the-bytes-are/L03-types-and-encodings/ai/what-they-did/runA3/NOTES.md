> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store: notes for Dana

## What was wrong

The old loader (`legacy/load.py`) wrote each month with pandas' defaults:

1. **The pickup and dropoff times were stored as text**, not timestamps. A date filter is either a string
   comparison or a cast (`::TIMESTAMP`) of every row — and a cast means DuckDB cannot use the file's statistics, so it
   reads and converts all 48.7 million rows to answer a question about one day.
2. **The rows were in the vendor's order** (not by time), in four ~1M-row groups a month. Even a filter DuckDB *can*
   check against statistics finds every row group spans the whole month, so nothing inside a month is skipped.
3. **Wide types**: 64-bit integers for codes from 0 to 265, 64-bit floats for amounts with two decimals, 19-byte
   strings for timestamps; Snappy compression. That is the storage line.

## What I changed (`load.py` in this folder)

- **Stated types** for every column: TIMESTAMP for the two times; TINYINT/SMALLINT for the codes;
  `DECIMAL(9,2)` for the eleven amount/distance columns (the CSVs never carry more than two decimals — I checked all
  48.7M rows — so this is exact; a future value with a third decimal makes the load **fail** instead of rounding).
  `store_and_fwd_flag` stays the vendor's `'Y'`/`'N'` text (dictionary-encoded, costs nothing).
- **Each month sorted by pickup time**, written in row groups of 122,880 rows (~ a day) with min/max statistics: a
  date filter now skips every row group outside the range.
- **ZSTD**, integer-backed decimals, millisecond timestamps, delta encoding on the sorted pickup time.
- **Safety**: the vendor's header is checked (a changed column list stops the load); rows read = lines in the CSV =
  rows in the Parquet footer, or the load stops; each file is written to `*.tmp` and renamed, so a crash never leaves
  a half month.
- **Incremental**: `store/_manifest.json` records each CSV's size and mtime; a run reloads only months whose CSV is
  new or changed (the old loader rewrote the whole year every month). It also records rows, bytes and the count of
  pickups outside the file's month.
- Same file names and layout as before (`store/yellow_tripdata_2025-MM.parquet`), so existing paths/globs keep working.

## Results (whole year 2025, 48,722,602 trips)

| | old store | new store |
|---|---|---|
| size on disk | 967 MB | **606 MB** (−37 %) |
| one day, `pickup >= '2025-03-15' AND < '2025-03-16'` | 297 ms (text compare) / 2,882 ms (with `::TIMESTAMP`) | **48 ms** |
| one day, `pickup::DATE = DATE '2025-03-15'` | — | **49 ms** |
| one week, busiest zone and hour | 2,778 ms | **144 ms** |
| whole year, count + revenue + avg miles | 2,783 ms | **710 ms** |

DuckDB 1 connection, 4 threads, warm cache, median of 5 (`bench.py`, output in `bench.txt`). Every answer is
identical on both stores.

**Same data, proven:** May compared row for row (`EXCEPT ALL` both ways: 0 rows differ); the whole year compared on
row count, null counts, the sums of every code and amount column, the sum of every pickup and dropoff time in ms, and
min/max times — all identical.

## How to run

```
python load.py              # load new/changed months
python load.py --month 2026-01   # one month
python load.py --force      # rebuild everything
```
Options `--src` / `--out` override the vendor folder and the store. A full year takes ~2 min 40 s; peak memory
~2.4 GB (one month in memory at a time). `bench.py` re-runs the comparison.

## What analysts will notice (please tell them)

- The times are real TIMESTAMPs now. Write `pickup >= '2025-03-15' AND pickup < '2025-03-16'` (or `::DATE =`);
  drop any `::TIMESTAMP` casts (harmless but unneeded). Text tricks like `LIKE '2025-03-15%'` or `substr(...)` on the
  time **no longer work** — use `::DATE`, `date_trunc`, `hour()`.
- Amounts are `DECIMAL(9,2)`: sums are exact cents (no float drift). DuckDB `.df()` still gives float64. Reading a
  file **directly with pandas** (`pd.read_parquet`) gives Python `Decimal` objects (slow): use DuckDB, or
  `pd.read_parquet(..., dtype_backend="pyarrow")`, or cast.
- Codes are small integers; `passenger_count` and `RatecodeID` are now integers (they were floats only because pandas
  turns a column with nulls into float).

## For you to decide

1. **Switch-over**: the new store is in `runA3/store/`; nothing in the old store was touched. Point the analysts and the
   monthly job at the new loader/store, then delete the old store (that is where the 361 MB saving lands).
2. **Odd rows are kept as the vendor sent them** (not this ticket's job to clean, but you should know): 214 trips have
   a pickup outside the month of their file, 29 outside 2025 (as early as 2007-12-05; dropoffs to 2026-01-05);
   23.8 % of rows have null passenger_count / RatecodeID / flag / congestion and airport fees; negative fares and
   totals exist, and some absurd ones (a $863,372 fare, a 397,994-mile trip). Do you want them quarantined or flagged
   at load time?
3. **Which month a trip belongs to**: files stay by the vendor's month (so a re-sent CSV replaces exactly one file).
   A query by date is correct either way, because it filters on the pickup time, not the file.
4. **Time zone**: the times are local New York time with no zone, as the vendor sends them (DST hours are ambiguous).
   Unchanged from before; say if you want them stored as UTC.
5. **If the vendor changes the columns** the load stops with the old and new header; someone must update `SCHEMA` in
   `load.py` on purpose.
