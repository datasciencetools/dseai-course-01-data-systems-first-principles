> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store: what changed, what it bought, measured

For Dana. Everything here was measured on the whole of 2025 (12 files, 48,722,602 trips) on this machine; the full
tables are in `measure/REPORT.md`, the raw numbers in `measure/*.json`.

## The result in four lines

- **Stored: 1,013.7 MB → 562.9 MB (−44%).** Every one of the 20 columns is smaller than before.
- **Read by a one-day question: 60.3 MB → 1.2 MB (−98%)**; a week 51.5 → 2.9 MB; a month 84.5 → 12.4 MB; a
  whole-year count by month 259.4 → 27.8 MB. The answers are the same (see "Values" below).
- **No value changed:** every month of the new store was compared row for row with the vendor's CSV text and with the
  old store — 0 differences, both ways, all 12 months; a planted one-cent change is caught (the check's control).
- Why a day cost as much as the year: the pickup time was stored as TEXT, the rows were in the vendor's order, and a
  file had only 4–5 row groups of a million rows, each spanning about the whole month — so DuckDB could skip almost
  nothing and read ~40 MB of pickup strings to find one day.

## What changed, and what each change bought (stored bytes, whole year)

Each step is a full rebuild of the year that differs from the one before it by that change alone; the per-column
table is in `measure/REPORT.md` ("Bytes STORED, per column").

| change | stored | what it does |
|---|--:|---|
| 1. exact, narrow types | −87.5 MB | pickup/drop-off from 19-byte text to TIMESTAMP (−41 / −45 MB); ids and counts to int8/int16; money and distance to DECIMAL(9,2) |
| 2. rows sorted by pickup time | −5.1 MB | (big for the time columns, −60/−22 MB; it scattered the vendor's blank fields: +7 to +9 MB on 7 code/fee columns, repaid by step 6) |
| 3. one row group per pickup day | +40.9 MB | smaller groups compress a bit worse under snappy — bought for the READS (a day = one row group); repaid by step 4 |
| 4. zstd instead of snappy | −240.8 MB | the largest single saving, on every column |
| 5. an encoding per column | −111.1 MB | delta for pickup (−83 MB), plain for drop-off (−21 MB), byte-stream-split for distance and tip (−5 / −3 MB) |
| 6. inside a day, the blank rows apart | −45.7 MB | the 11.6 M trips with no rate code (and no passengers, flag, congestion fee, airport fee) kept together: −6 to −8 MB on each of those columns and on fare, +7 MB on pickup |
| 7. a small footer | −1.5 MB | min/max only on the two times, no Arrow schema copy, no page index — read by EVERY query (below) |

Per column, before → after (MB stored): pickup 257.8 → 27.0 · drop-off 266.8 → 138.8 · total_amount 87.8 → 86.0 ·
trip_distance 73.7 → 64.8 · fare 72.9 → 61.4 · tip 58.4 → 45.9 · DOLocationID 53.3 → 38.8 · PULocationID 49.3 → 36.2 ·
extra 16.3 → 12.5 · cbd_congestion_fee 11.9 → 6.9 · passenger_count 10.9 → 7.5 · VendorID 10.4 → 6.8 · tolls 9.8 → 6.1 ·
payment_type 8.0 → 5.2 · congestion 6.3 → 4.3 · RatecodeID 6.0 → 4.4 · Airport_fee 6.0 → 4.1 · mta_tax 3.7 → 2.6 ·
improvement 3.6 → 2.7 · store_and_fwd_flag 0.44 → 0.44.

**What each column costs a reader** (`SELECT min(col)`, one day / the whole year, MB): every column's one-day read
fell from 40–80 MB to 0.86–1.27 MB (−98%: the day-group change); the whole-year read of each column fell by the same
proportion as its stored size (pickup 259.4 → 27.8, drop-off 268.4 → 139.6 …). The full table is in
`measure/REPORT.md` ("Bytes READ by DuckDB, per column"), and the five analyst questions at every step under
"The analysts' questions".

How bytes READ were measured: the process's own read counter (`/proc/self/io` `rchar`, every byte DuckDB read from
the files, cached or not) around each query alone, on a fresh DuckDB connection with its file caches off; the count
is identical on every run. Times are in the report too, but this machine is shared and its page cache warm: read
them as "all well under a second", not as a benchmark.

## How to run it

    cd /work/trial/runB3
    python load.py            # the whole year -> ./store (~30–80 s)
    python load.py 2026-01    # the monthly run: only the month that landed

Each month is written to a temporary name and renamed when complete (a crash never leaves half a month). Peak memory
2.8 GB (the largest month). The checks:

    python tools/test_load.py                                   # what the loader must refuse, and the row order (seconds)
    python tools/verify_values.py store ../legacy/store measure/verify_values.json   # no value changed (~5 min)
    python tools/verify_control.py                              # the check above catches a one-cent change
    python tools/measure_store.py store measure/store_new.json  # bytes stored and read
    python tools/ladder.py [step]  ;  python tools/report.py    # the step-by-step builds, and measure/REPORT.md

## Values — what "no value may change" was held to

- **Against the CSV text:** timestamps printed back and compared character for character, integers the same, money
  compared at 6 decimals, a blank field against NULL — 0 rows different in either direction, every month.
- **Against the old store:** each new value converted to the old type (decimal → float64, timestamp → its text) and
  compared EXACTLY (no tolerance) — 0 rows different. So the old store's floats were the correctly rounded vendor
  numbers, and the new decimals are those numbers exactly.
- **The loader refuses, with the reason, anything it cannot store exactly:** a third decimal, a fee over 9,999,999.99,
  an id over its integer, a fractional second or other timestamp format, text such as `NA` in a number, a flag other
  than Y/N, a missing pickup, and any new, missing or renamed vendor column. The old loader would have let pandas
  guess silently (a blank turned a count into a float; an odd value turned a column into text).

## What Dana should know

1. **The column types changed — tell the analysts.** `tpep_pickup_datetime` / `tpep_dropoff_datetime` are TIMESTAMPs
   (a filter written as `>= '2025-03-14'` works unchanged; string functions on them, e.g. `substr(...)`, no longer
   do). Money and distance are DECIMAL(9,2): sums are now exact; against the old float sums the five test questions
   differ by at most 4e-14 relative (counts and keys identical). Ids and counts are small integers.
2. **Row order is not the vendor's** (by day, then the blank rows apart, then pickup time). No value or row changed;
   anyone relying on file order (nobody should) would notice.
3. **Times are wall-clock New York time with no time zone**, exactly as the vendor writes them — the old store too.
   The 01:00–02:00 hour of 2025-11-02 happened twice (11,687 pickups in it) and cannot be told apart; durations across
   the DST change are off by an hour. Unchanged from before; worth knowing.
4. **The vendor's data has oddities, kept as delivered:** 214 trips sit in a file whose month is not their pickup
   month (29 of them before 2025, back to 2007); 2,235 trips end before they start; 11,611,894 trips (24%, nearly all
   payment_type 0) have no rate code, passenger count, flag, congestion surcharge or airport fee; fares run to
   −1,807.60 and 863,372.12. A time filter finds the stray rows wherever they are filed.
5. **Readers:** distance and tip use the BYTE_STREAM_SPLIT encoding for decimals, a newer Parquet feature. DuckDB
   (2.0.1 here) and pyarrow 26 read it; an old Spark or pyarrow may not. If anything other than DuckDB reads the
   store, check it — or drop those two lines in `load.py` `ENCODING` (costs ~7 MB a year).
6. **Min/max statistics are kept only on the two times.** On the other columns they never skipped anything (every
   day holds every zone, fee and vendor) but made every query read a bigger footer (~0.9 MB more per query). A
   query filtering on, say, `fare_amount > 500` reads that column whole — as it effectively did before.
7. **The old loader rewrote every month on every run;** the new one takes the months to load (`load.py 2026-01`).

## Decisions for Dana

- **How hard to pack inside a day.** Measured alternatives (whole year): time order only — 608.6 MB stored, a
  whole-year pickup scan 20.9 MB; **blank rows apart (chosen) — 562.9 MB, 27.8 MB**; ordered by rate code, payment
  type and vendor — 541.7 MB, 49.6 MB (month question 14.1 MB instead of 12.4). The choice trades bytes stored
  against bytes read by wide-range questions; I chose the middle because the ticket says most questions are a day to
  a month. If the bill makes storage dearer than reads by a lot, set `CLUSTER = ["RatecodeID", "payment_type",
  "VendorID"]` in `load.py` (−21 MB more stored, +22 MB per whole-year question).
- **The fixed cost of a query is now most of a one-day query:** DuckDB opens all 12 files and reads each one's tail
  and footer (~0.8 MB of the 1.2 MB). Laying the files out as `year=2025/month=03/...` (Hive partitions) would let a
  query filtering on those keys skip whole files — but it changes how analysts write queries. Not done; yours to
  decide.
- **The drop-off time is now the biggest column (139 MB, 25%).** Storing a trip duration instead would shrink it a
  lot, but that changes what the column is. Not done.
- **DECIMAL(9,2) caps a money value at 9,999,999.99** (the year's largest is 863,380.37). A bigger value stops the load
  and says so; widening to DECIMAL(18,2) is one line.

## Files

    load.py                 the new loader (the only thing to deploy)
    store/                  the new store, 2025-01 … 2025-12, built by `python load.py`
    tools/test_load.py      the loader's refusals and row order
    tools/verify_values.py  the value proof; tools/verify_control.py its control
    tools/measure_store.py  bytes stored per column, bytes read per query (DuckDB)
    tools/ladder.py         the step-by-step builds; tools/report.py -> measure/REPORT.md
    tools/profile_csv.py, encoding_trials.py, order_trials.py   the measurements the choices were made on
    measure/                REPORT.md, every measurement (JSON) and the build logs
