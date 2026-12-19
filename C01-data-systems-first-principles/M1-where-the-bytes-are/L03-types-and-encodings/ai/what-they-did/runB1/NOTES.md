> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — the trips store: notes for Dana

## In one paragraph

The store was slow for two reasons and large for one. **Slow:** the pickup time was stored as TEXT and the rows of a
month were in the vendor's order, in four ~1-million-row blocks ("row groups"), so DuckDB could not skip anything
inside a month — and an analyst who compares the pickup time to a real timestamp has to cast the text, which turns
off skipping altogether: that one-day question read **311 MB, three times what a whole-year question reads**
(97 MB). That is the "a day costs as much as the year" complaint, measured. **Large:** the two times as text, codes
and counts as 64-bit numbers or doubles, and snappy compression. The new loader writes the same rows, the same
values, the same file names, with: stated types, rows sorted by pickup day with **one row group per pickup day**,
zstd, and delta-encoded timestamps. **The store goes from 1,013.7 MB to 575.8 MB (−43 %); a one-day question reads
2.4 MB instead of 60–311 MB (÷26 to ÷132), a week ÷12, a month ÷4; a whole-year question about the same.** Every one
of the 48,722,602 rows is proven identical to the legacy store (`verify.py`). Per-column figures, and which change
bought each byte: `MEASUREMENTS.md`.

## Files

| file | what |
|---|---|
| `load.py` | the new loader (replaces `legacy/load.py`) |
| `store/` | the new store it wrote: the 12 months of 2025, same file names as the legacy store |
| `verify.py` | proves no value changed (every row of every month, both directions) |
| `measure.py` | measures each change's cost/saving; writes `MEASUREMENTS.md` and `measurements.json` |
| `MEASUREMENTS.md` | the figures: per column stored, per question read, before/after each change |
| `build.log`, `verify.log`, `measure.log` | the outputs of the last runs |

## How to run

```
PY=python
$PY load.py                                    # the whole year -> ./store   (about 2 minutes, < 1.6 GB of memory)
$PY load.py /path/to/yellow_tripdata_2026-01.csv   # only the month that just landed
$PY load.py --out /some/other/store ...         # write somewhere else
$PY verify.py [NEW_STORE] [LEGACY_STORE]        # exit 0 = every month identical
$PY measure.py                                  # re-measure (about 10 minutes; needs ~1 GB of scratch disk)
```

A month is written to `<name>.parquet.partial`, read back, its row count checked, and only then renamed into place:
a crash never leaves half a month in the store, and re-running a month replaces it whole.

## What changed, and what each change bought (the year; details in MEASUREMENTS.md)

| change | stored | what it buys |
|---|---:|---|
| legacy | 1,013.7 MB | |
| 1. **stated types** — the two times as TIMESTAMP (were text); VendorID, payment_type, passenger_count, RatecodeID as 8-bit integers, the two location ids as 16-bit (were 64-bit integers, or doubles because of empty cells); money and distance stay DOUBLE | 927.4 MB (−86 MB) | the pickup/dropoff columns −41/−45 MB; and filters on the pickup time work without a cast, so DuckDB can skip on them: "day, column cast" 311 → 54 MB read |
| 2. **sort by pickup day, then vendor, payment type, pickup time; one row group per day** | 881.2 MB (−46 MB) | the big one for READS: a day touches 1 of 392 row groups instead of 7 of 53: 54 → 2.8 MB. Vendor/payment-type almost vanish (−10, −8 MB); fare/total cost a little more (below) |
| 3. **zstd (level 9) instead of snappy** | 685.0 MB (−196 MB) | every column smaller; the most on the times (−77/−47) and the location ids (−13/−11) |
| 4. **DELTA_BINARY_PACKED for the two timestamps** (instead of a dictionary) | 575.8 MB (−109 MB) | pickup 130 → 40 MB (sorted times are small steps), dropoff 160 → 141 MB |

Per column, legacy → new (MB stored, the year): pickup 257.8 → 39.8 · dropoff 266.8 → 141.4 · total_amount 87.8 →
89.2 · fare_amount 72.9 → 75.5 · trip_distance 73.7 → 67.6 · tip_amount 58.4 → 44.2 · DOLocationID 53.3 → 38.9 ·
PULocationID 49.3 → 36.3 · extra 16.3 → 7.5 · cbd_congestion_fee 11.9 → 6.6 · passenger_count 10.9 → 7.3 ·
VendorID 10.4 → 0.2 · tolls_amount 9.8 → 5.6 · payment_type 8.0 → 0.2 · congestion_surcharge 6.3 → 3.5 ·
RatecodeID 6.0 → 4.0 · Airport_fee 5.9 → 3.6 · mta_tax 3.7 → 1.8 · improvement_surcharge 3.6 → 1.2 ·
store_and_fwd_flag 0.4 → 0.4 · footers 0.2 → 1.0.

Bytes read per question (DuckDB, whole store, same SQL on both): see the table in `MEASUREMENTS.md` — day 60.4 →
2.4 MB; day written with a cast (`CAST(tpep_pickup_datetime AS TIMESTAMP) >= TIMESTAMP '…'` or `…::DATE = DATE '…'`)
311.3 → 2.4 MB; week 59.1 → 5.1; month 56.5 → 13.6; the whole year 97.5 → 91.3.

How it was measured: stored = each column chunk's compressed size in the files' own footers (exact bytes on disk);
read = bytes the DuckDB process actually read from the files during the query (`/proc/self/io`), median of three
fresh processes, DuckDB's file cache off. The seconds are on a warm page cache on this machine and are only
indicative; the bytes are what you are billed on.

## Tried and NOT taken (measured on January)

- **DECIMAL(9,2) for money and distance** instead of DOUBLE: it buys no storage (≈ the same bytes: the columns are
  dictionary-encoded, so the stored width hardly matters), and it changes what analysts get back: SUMs become exact
  decimals (different digits from today's float sums), and pyarrow/pandas convert DECIMAL to float differently from
  the CSV's own value for ~14 % of the fares (pyarrow's cast is not correctly rounded: 494,774 of January's fares came
  out a different double). Kept DOUBLE: every stored double is the very one the legacy store holds. **Yours to decide**
  if you want exact money arithmetic — it is a semantics decision, not a cost one.
- **BYTE_STREAM_SPLIT or PLAIN** for the money/distance doubles: 1.2–5.9× bigger than the dictionary (BYTE_STREAM_SPLIT) and 1.2–1.5× (PLAIN). Rejected.
- **Sorting a day by pickup location too**: smaller location columns, but it breaks the pickup time's order and the
  file grew (43.3 vs 40.2 MB for January). Rejected; vendor + payment type first is the best of four orders tried.
- zstd level 15 instead of 9: ~2 % smaller on January; 9 kept.

## What you should know / decide

1. **Values: none changed** — `verify.py` compares every row of every month with the legacy store as a multiset in
   both directions, floats exactly, NULL = NULL: 12 of 12 months IDENTICAL, 48,722,602 rows. **Row ORDER did
   change** (rows are sorted by pickup day). Anything that relies on a file's row order or row number will see a
   different order.
2. **Types the analysts will see change.** The two times are TIMESTAMP, not text. Comparing them to a text literal
   (`>= '2025-03-14'`) still works, and now so does `>= TIMESTAMP '2025-03-14'` (on the legacy store that is an
   error). **But text functions on them — `LIKE '2025-03%'`, `substr(...)`, `left(...)` — will fail or change**; they
   should become `date_trunc` / `strftime` / a range. Worth a note to the analysts before the switch. The times are
   naive local times, exactly as the vendor writes them (no time zone added); pandas reads them as `datetime64[ms]`.
   Integers come back as TINYINT/SMALLINT: `SUM(passenger_count)` is now an integer, not a double (same value).
   In pandas, an integer column with NULLs still becomes float64 with NaN, as before.
3. **Float sums are not reproducible to the last digit — on either store.** DuckDB adds floats in whatever order its
   threads finish: the legacy store alone gave 939188305.2403321 and then 939188305.2403204 for the same sum. So a
   float SUM may differ in its last digits (at most 6e-13 relative, measured) between the old and new store; counts and exact
   (`::DECIMAL(18,2)`) sums are identical (`MEASUREMENTS.md`, "Same answers"). If anyone reconciles money to the cent,
   they should sum as DECIMAL (point 1 of "Tried and not taken" is the store-level version of that decision).
4. **The schema is now enforced.** A new column in the vendor's export, a code above 127 in an 8-bit column, a
   location id above 32,767, or a fraction in a count stops the load with the vendor file's own error, before anything
   is written. That is deliberate (the old loader would silently have widened or retyped a column, month by month);
   when it fires, a person decides the new type in `load.py`'s `SCHEMA`.
5. **Rows outside their file's month stay in their file.** Each vendor file carries a few rows whose pickup is in
   another month (7–33 per file, 214 in the year, as old as 2007-12-05). They are kept where the vendor put them (the
   file still equals the vendor's export), each in its own small day-row-group, so they cost other questions nothing.
   A question about, say, 2025-01-31 must still read every month file's footer, which is cheap (a count over the whole store reads under 2 MB).
   If you would rather have files hold strictly one pickup month, the loader would have to rewrite an earlier month
   when a late row arrives — your call; I did not, to keep "one vendor file → one store file".
6. **One small regression:** `fare_amount` (+2.6 MB, +4 %) and `total_amount` (+1.4 MB, +2 %) are a little larger
   than before: each daily row group repeats its own dictionary of fare values. It is the price of daily row groups
   (which buy ÷26 on a one-day question) and is far smaller than what the other columns save.
7. **Storage still grows**, about 48 MB a month instead of about 85 MB — a store that adds a month every month will
   always grow; the slope roughly halved.
8. **Cut-over:** the new loader writes the same file names; pointing the analysts' path at the new store (or running
   `load.py --out <the production store folder>`) is the whole switch. I did not touch the legacy store or loader.
   The new store has not been read by the analysts' real queries — I measured six representative ones; a day of
   their real query log through both stores would be the honest final check.
