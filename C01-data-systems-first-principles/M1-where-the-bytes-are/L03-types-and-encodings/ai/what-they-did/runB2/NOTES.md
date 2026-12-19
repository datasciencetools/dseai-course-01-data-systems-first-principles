> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store: what changed, what it bought, how to run it

For Dana. Everything below was measured on the whole year 2025 (12 files, 48,722,602 trips) on this machine; the
scripts that measured it are in this folder and re-run unchanged.

## In one paragraph

The old store kept both trip times as **text**, in four or five row groups of a million rows per month in the
vendor's order, so every row group spans the whole month and DuckDB cannot skip any of it: a one-day question read
the whole month's columns (~60 MB) — as much as, or more than, a three-column question about the whole year. The new
loader parses the times into real timestamps, writes **one row group per pickup day**, compresses with **zstd**, and
encodes the times as **deltas**. Result: **the store is 567 MB instead of 1,014 MB (0.56×)**, a **one-day question
reads 2.3 MB instead of ~61–64 MB (≈ 27× less)**, a week 5.5 MB instead of ~61–64 MB, a month 18.6 MB instead of
~97–100 MB. **Not one value changed**: every one of the 48.7 M rows × 20 columns was compared with the old store bit
for bit (`verify.py`: 12 of 12 months identical).

## How to run

    PY=python
    $PY load.py                    # every vendor CSV -> ./store/   (the year: ~110 s, peak 1.9 GB memory)
    $PY load.py --only 2026-01     # one month, when the vendor's file lands
    $PY verify.py                  # every value of ./store against the legacy store (~4 min, < 1.2 GB)
    $PY measure_storage.py         # bytes stored per column per change -> storage.md   (~3.5 min)
    $PY measure_queries.py         # bytes read + time, legacy vs new  -> queries.md    (~1.5 min)
    $PY measure_reads_by_step.py   # bytes read per change, one-day queries -> reads_by_step.md (~5 min)

`load.py` keeps the old loader's contract (same source folder, one `yellow_tripdata_YYYY-MM.parquet` per vendor
file, same 20 column names in the same order). A file is written as `*.partial` and renamed when whole, so a crash
never leaves a half month under its real name. Analysts point DuckDB at `store/*.parquet` as before.

## What changed, and why

| # | change | why |
|---|---|---|
| 1 | **Types.** The CSV is read against an explicit schema (never inferred): the two times → `TIMESTAMP` (were `VARCHAR`); `passenger_count`, `RatecodeID` → `SMALLINT` (were `DOUBLE` holding 1.0, 2.0 …); `VendorID`, `PULocationID`, `DOLocationID`, `payment_type` → `SMALLINT` (were `BIGINT`). Money and distance stay `DOUBLE`. | A timestamp is 8 bytes and sorts/filters as time; text is 19 bytes + length. Every cast is a **safe** cast: a value that would change (1.5 passengers, a zone id that does not fit, a time with an impossible date or a sub-second part) **stops the load with an error**; nothing is rounded. A CSV whose header is not exactly the expected 20 columns is refused too. |
| 2 | **Layout.** Rows ordered by pickup **day**; each day is its own row group (392 row groups for the year instead of 53). Within a day: rows whose meter fields came missing, then VendorID, then payment_type, then pickup time. | Each row group's min/max statistics on `tpep_pickup_datetime` now name exactly one day, so DuckDB skips every other day. The in-day order puts equal values next to each other (it shrank VendorID 10.4 → 0.2 MB and payment_type 8.0 → 0.2 MB). Only the **order of rows** changes. |
| 3 | **zstd** (level 3) instead of snappy. | Smaller everywhere; level 9 measured only 0.2 % smaller on March and twice as slow to write. |
| 4 | **DELTA_BINARY_PACKED** on the two times instead of a dictionary. | Sorted times are nearly consecutive numbers: deltas pack the pickup column 133 → 43.5 MB. |

## Bytes STORED per column — before, after, and which change bought it (whole year, MB = 10^6 bytes)

Each step is applied on top of the previous one (S1 → S4); the "bought by" column lists the savings by step, largest
first. Measured from the Parquet footers of all twelve files written at every step (`storage.md`, `storage.json`).

| column | before (S0) | S1 types | S2 layout | S3 zstd | after (S4) | after/before | bought by (MB saved) |
|---|---:|---:|---:|---:|---:|---:|---|
| VendorID | 10.4 | 10.3 | 0.2 | 0.2 | 0.2 | 0.02 | layout 10.1 |
| tpep_pickup_datetime | 257.8 | 216.9 | 206.4 | 133.2 | 43.5 | 0.17 | delta 89.7, zstd 73.2, types 40.9, layout 10.5 |
| tpep_dropoff_datetime | 266.8 | 221.8 | 207.7 | 159.2 | 141.8 | 0.53 | zstd 48.5, types 45.0, delta 17.4, layout 14.1 |
| passenger_count | 10.9 | 10.9 | 11.0 | 7.3 | 7.3 | 0.67 | zstd 3.7 |
| trip_distance | 73.7 | 73.7 | 73.9 | 68.2 | 68.2 | 0.92 | zstd 5.7 |
| RatecodeID | 6.0 | 5.9 | 6.0 | 4.0 | 4.0 | 0.68 | zstd 1.9 |
| store_and_fwd_flag | 0.4 | 0.4 | 0.4 | 0.4 | 0.4 | 0.89 | (nothing material) |
| PULocationID | 49.3 | 49.3 | 49.3 | 36.2 | 36.2 | 0.73 | zstd 13.1 |
| DOLocationID | 53.3 | 53.3 | 49.5 | 38.9 | 38.9 | 0.73 | zstd 10.6, layout 3.8 |
| payment_type | 8.0 | 8.0 | 0.2 | 0.2 | 0.2 | 0.03 | layout 7.8 |
| fare_amount | 72.9 | 72.9 | 73.1 | 62.0 | 62.0 | 0.85 | zstd 11.0 |
| extra | 16.3 | 16.3 | 10.6 | 7.9 | 7.9 | 0.48 | layout 5.7, zstd 2.7 |
| mta_tax | 3.7 | 3.7 | 2.4 | 1.7 | 1.7 | 0.47 | layout 1.3, zstd 0.7 |
| tip_amount | 58.4 | 58.4 | 50.1 | 44.6 | 44.6 | 0.76 | layout 8.3, zstd 5.5 |
| tolls_amount | 9.8 | 9.8 | 9.2 | 6.2 | 6.2 | 0.63 | zstd 3.0, layout 0.6 |
| improvement_surcharge | 3.6 | 3.6 | 1.5 | 1.2 | 1.2 | 0.33 | layout 2.1, zstd 0.3 |
| total_amount | 87.8 | 87.8 | 94.6 | 88.1 | 88.1 | 1.00 | zstd 6.5, **layout −6.8** (see below) |
| congestion_surcharge | 6.3 | 6.3 | 5.0 | 3.5 | 3.5 | 0.55 | zstd 1.5, layout 1.4 |
| Airport_fee | 5.9 | 5.9 | 5.1 | 3.6 | 3.6 | 0.60 | zstd 1.5, layout 0.9 |
| cbd_congestion_fee | 11.9 | 11.9 | 9.6 | 6.6 | 6.6 | 0.55 | zstd 3.1, layout 2.3 |
| **all columns** | **1,013.4** | 927.2 | 865.8 | 673.2 | **566.2** | **0.56** | |
| files on disk | 1,013.7 | 927.4 | 866.8 | 674.2 | 567.1 | 0.56 | |

Honest notes on this table:
- **Narrowing the integer columns bought almost nothing on disk** (VendorID 10.4 → 10.3; the others unchanged):
  Parquet already stores them dictionary- and bit-packed. Their type change is for correctness and for DuckDB's
  memory, not for the bill. The "types" saving is the two times (text → timestamp: 86 MB).
- **`total_amount` costs the same as before** (88.1 vs 87.8): ordering by day cost it 6.8 MB (the vendor's file
  order happened to suit it), zstd won it back. Every other column is smaller.
- **Small row groups have a price**: a row group per day instead of ~1 M rows costs roughly 1–2 % in size (measured
  on March: 128 k-row groups +1.2 % vs 1 M-row groups). It is what buys the read savings below.

## Bytes READ per query — before and after (DuckDB, `queries.md`)

Measured as the bytes each query's process actually read from the Parquet files (`rchar` from `/proc/self/io`, a
fresh process and DuckDB connection per query, median of 3). The same SQL text runs on both stores, and both give
the same answer on every query. Time is with a warm OS cache on a 16-core machine (CPU, not disk).

| query | before MB read | after MB read | after/before | before s | after s |
|---|---:|---:|---:|---:|---:|
| one day, 3 columns | 60.7 (60.7–64.2) | 2.31 | 0.04 | 0.18 | 0.05 |
| one week, 3 columns | 64.2 (60.7–64.2) | 5.50 | 0.09 | 0.21 | 0.03 |
| one month, 3 columns | 96.7 (96.7–100.2) | 18.59 | 0.19 | 0.27 | 0.10 |
| whole year, 3 columns | 187.3 (178.0–194.7) | 158.04 | 0.84 | 0.15 | 0.24 |
| one day, hourly counts | 50.6 | 2.04 | 0.04 | 0.18 | 0.05 |
| one day, all 20 columns | 138.4 | 3.41 | 0.02 | 0.63 | 0.38 |

(Brackets: DuckDB's reads of the legacy files varied from run to run; the new store read the same bytes every run.)

**Which change bought the read savings** (`reads_by_step.md`, one-day query on 2025-03-05, each intermediate store
built in full and queried): legacy 64.2 MB → types 54.3 → **layout 2.68** → zstd 2.58 → delta 2.31. The layout (a row
group a day) bought ~95 % of it; the rest follows the stored sizes. For whole-year questions the bytes read follow the
stored bytes of the columns named (per-column year reads are in `queries.md`; e.g. pickup 259 → 45 MB, dropoff
268 → 144 MB, total_amount 89 → 90 MB).

Per column, a one-day question now costs 1.86–2.29 MB whatever column it names (legacy: 40–74 MB). About 1.86 MB of
that is a fixed floor: the pickup column for that day plus the twelve files' footers.

**Whole-year scans are ~0.09 s slower** (0.15 → 0.24 s, zstd decompresses more slowly than snappy and there are
more row groups). They read 16 % fewer bytes. If CPU time on full-year scans matters more than bytes, snappy is a
one-line change (it would cost +193 MB stored; see the S2/S3 columns above).

The filter forms analysts are likely to write all prune: `pickup >= '2025-03-05' AND pickup < '2025-03-06'`,
`BETWEEN`, `CAST(pickup AS DATE) = DATE '2025-03-05'`, `date_trunc('day', pickup) = …` — each read 2.12 MB.

## What analysts will notice (please tell them)

1. **The two time columns are `TIMESTAMP` now, not text.** Comparisons with `'2025-03-05'` literals work unchanged.
   Anything that treated them as **text** breaks or must change: `LIKE '2025-03-05%'`, `left(tpep_pickup_datetime,
   10)`, `strptime(tpep_pickup_datetime, …)`. Use `CAST(… AS DATE)`, `date_trunc`, `hour(…)` instead.
2. `passenger_count` and `RatecodeID` show as `1` instead of `1.0`; the IDs are `SMALLINT`. `avg()` still returns a
   double; DuckDB's `/` is still real division.
3. **Row order is different** (by day, not the vendor's order). Nothing should rely on it; a query without `ORDER BY`
   may return rows in another order than before.
4. A float `sum()` over many rows can differ in its last digits between the two stores because rows are added in a
   different order — the values are identical; this is float arithmetic. Every rounded-to-the-cent answer measured
   was identical.

## What you should know or decide

1. **Rows with impossible pickup times are kept where the vendor put them.** 214 rows sit in a month file whose month
   is not their pickup month: 21 picked up in December 2024, and **8 in 2007–2009** (e.g. 2007-12-05 in the March
   file) — the other 185 picked up within hours of the file's month boundary. I kept each in the vendor's file (no value may change, and lineage stays simple); a query by pickup date
   still finds them, because DuckDB reads statistics per day. **Decide** whether the 2007–2009 rows should be
   quarantined or flagged.
2. **24 % of trips (11,611,894) arrive with five meter fields missing together** (`passenger_count`, `RatecodeID`,
   `store_and_fwd_flag`, `congestion_surcharge`, `Airport_fee`) — always all five. They are stored as NULL, as
   before. Worth knowing before anyone averages passengers.
3. **Option not applied — drop-off as a duration:** storing `trip_seconds` (int32) instead of the drop-off timestamp,
   and serving `tpep_dropoff_datetime` from a view (`pickup + trip_seconds`), measured **141.8 → 80.5 MB for that
   column, 567 → 506 MB for the store** (another 11 %). It is lossless (both are whole seconds) but changes the
   files' schema: analysts would have to query a view, not the files. Your call.
4. **Option not applied — money as `DECIMAL(9,2)`:** every amount has at most two decimals, so it is lossless, but it
   saved only ~0.3 % (measured on March: 52.40 → 52.27 MB) and changes arithmetic (exact decimal sums instead of
   float sums). Worth doing for correctness one day, not for the bill.
5. **What was tried and rejected** (on March only, `explore/`): `BYTE_STREAM_SPLIT` on the floats doubled their size;
   zstd level 9 −0.2 % at 2× write time; timestamps in microseconds +7 % vs milliseconds; sorting strictly by
   pickup time (no in-day grouping) about +9 %; sorting by hour within the day +3 %.
6. **The time columns are stored in milliseconds** (Parquet has no "seconds" unit), as naive local time
   (`isAdjustedToUTC=false`), exactly as the vendor wrote them; DuckDB reads them as `TIMESTAMP`. The loader refuses
   a time with a sub-second part (none exist today).
7. **Missing-value strings follow the old loader**: the same strings pandas treats as missing (`""`, `NA`, `NULL`,
   `nan`, …) are NULL here, so the old and new stores agree on every NULL.
8. **The old store is untouched.** Switching analysts over = pointing them at this `store/`; the loader's monthly job
   is `load.py --only YYYY-MM`. Re-running a month rewrites only that month's file, atomically.

## Files

- `load.py` — the new loader · `verify.py` — every value against the legacy store (`verify.log`: 12 of 12 identical)
- `store/` — the new store, the whole year (12 files, 567 MB) · `build.log` — the run that wrote it
- `measure_storage.py` → `storage.md`, `storage.json` · `measure_queries.py` → `queries.md`, `queries.json`,
  `queries.log` · `measure_reads_by_step.py` → `reads_by_step.md`, `reads_by_step.json`, `reads_by_step.log`
- `explore/exp1–3.py` — the one-month experiments behind the choices (they write and delete their test files in the
  current folder)
