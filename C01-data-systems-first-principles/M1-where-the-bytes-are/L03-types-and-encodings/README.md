# DSEAI · Course 1, Data Systems First Principles · Lesson 3, Types and encodings

**Module 1, "Where the bytes are" · version `c01-l03-v1`**

| | |
| --- | --- |
| **Video** | **Why Your One-Day Query Can Read More Than the Whole Year** — VIDEO: (added at upload) |
| **Notebook** | [`dseai-C01-L03-types-and-encodings.ipynb`](dseai-C01-L03-types-and-encodings.ipynb) — every number in the video comes from it |
| **Lab** | [`lab/`](lab/) — "One change, one number", about 50 minutes |
| **Data** | the NYC TLC's yellow-taxi trips of 2025, as the vendor's CSV export — [the TLC's page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) · `python data/get_data.py --sample --csv` ([data/DATA.md](../../../data/DATA.md)) |
| **One page to keep** | [CHEATSHEET.md](CHEATSHEET.md) |

**The promise.** Choose a column's type from what queries ask of it, shrink a column without changing a single value,
and measure what each change bought — one change at a time.

**The one idea.** The TYPE decides how a filter may be written and still skip: a pickup time stored as text, filtered
with a cast, skips nothing. The ENCODING decides what is stored: a dictionary needs repeats, runs need order and
deltas pay most with it, and compression works on top of both. And a saving you did not measure is a claim.

## Chapters

CHAPTERS: (added at upload)

## The three outcomes

After this lesson you can:

1. **choose** a column's type from what queries ask of it;
2. **explain** dictionary, run-length and delta encoding — and when each stops helping;
3. **measure** a store's size and a query's bytes before and after each change, one change at a time.

## What the AI did

The ticket ("the store is slow, a day takes as long as the year, the bill keeps growing") went to six fresh agents,
three plain and three with one paragraph more (most questions filter on pickup time; every byte stored and read is
billed; measure each column's cost before and after; no value may change). All six found the text and fixed it; none
changed a value. But all six also narrowed the code columns, and two plain runs counted the 64-bit codes among the
reasons the store was large — a saving claimed, never measured: narrowing the payment type alone saves half a percent.
[`ai/`](ai/): the tickets, the legacy loader the ticket is about (`ai/starting-point/`), what each agent wrote, the
trial record, the audit checklist.

## Key numbers, and where they come from

Measured by the lesson's notebook on the whole year (DuckDB 2.0.1, pyarrow 26.0.1,
pandas 3.1.1, Python 3.14.4, on a machine with 16 threads). "Bytes read" = what a process's reads returned on data files (strace);
a column's SIZE = its chunks' compressed bytes in the footers. `figures-film.json` holds every figure of the film's
run (section 13's, the corrected film's, under `film5`; the figures of sections 1 to 12 that move from run to run are
the first cut's run, as the film shows them — the corrected film's run measured them again: `film5.measured_again`).

| What | The film's run | Notebook cell · figure |
| --- | --- | --- |
| The legacy store: trips, in twelve files | 48,722,602 | `legacy` · `legacy.rows` |
| The legacy store (FILE SIZE) | 1,013.7 MB | `legacy` · `legacy.bytes` |
| Its pickup time's type | large_string | `legacy` · `legacy.pickup_type` |
| One day, as analysts write it (a CAST): bytes read | 342.9 MB | `day-legacy` · `day_legacy.read` |
| … median of ten runs (all the machine's threads) | 342.2 MB | `day-legacy` · `day_legacy.ten_runs.median` |
| … least of ten runs | 332.2 MB | `day-legacy` · `day_legacy.ten_runs.least` |
| … most of ten runs | 343.2 MB | `day-legacy` · `day_legacy.ten_runs.most` |
| … a later run, 16 threads: median of five | 344.3 MB | `film5-threads` · `film5.threads.by_count.16.day.median` |
| … a later run, 4 threads: median of five | 289.2 MB | `film5-threads` · `film5.threads.by_count.4.day.median` |
| … a later run, 1 thread: median of five | 267.7 MB | `film5-threads` · `film5.threads.by_count.1.day.median` |
| The whole year's average fare: bytes read | 74.6 MB | `day-legacy` · `year_legacy.read` |
| One day as a text RANGE: bytes read | 50.7 MB | `day-legacy` · `range_legacy.read` |
| The pickup column before compression (its pages partly dictionary-encoded): text | 1,084.6 MB | `legacy` · `legacy.pickup_raw` |
| … as a timestamp (partly dictionary-encoded too) | 371.6 MB | `ladder-measure` · `ladder.typed.pickup_raw` |
| The pickup column written PLAIN, no compression: text | 1,120.8 MB | `film5-boards` · `film5.plain_pickup.text` |
| … as a timestamp | 390.0 MB | `film5-boards` · `film5.plain_pickup.timestamp` |
| The ladder — TYPED: the store | 1,003.2 MB | `ladder-measure` · `ladder.typed.bytes` |
| … TYPED: one day (the cast) reads | 49.6 MB | `ladder-measure` · `ladder.typed.day.read` |
| … + ZSTD: the store | 818.5 MB | `ladder-measure` · `ladder.zstd.bytes` |
| … + SORTED by pickup: the store | 758.7 MB | `ladder-measure` · `ladder.sorted.bytes` |
| … + SORTED: one day reads | 20.0 MB | `ladder-measure` · `ladder.sorted.day.read` |
| What the sort cost — the fare: before (+ ZSTD) | 59.0 MB | `ladder-measure` · `ladder.zstd.fare` |
| … after (+ SORTED) | 67.2 MB | `ladder-measure` · `ladder.sorted.fare` |
| … the fare's distinct values in the median row group: before | 2,780 | `film5-sort` · `film5.sort.fare.distinct_median.before` |
| … after | 8,460 | `film5-sort` · `film5.sort.fare.distinct_median.after` |
| … the fare's bits a row in its data pages (uncompressed bytes, page headers included, × 8 / rows): before | 11.8 | `film5-sort` · `film5.sort.fare.bits_a_row_in_data_pages.before` |
| … after | 13.3 | `film5-sort` · `film5.sort.fare.bits_a_row_in_data_pages.after` |
| What the sort cost — the payment type: before (+ ZSTD) | 5.1 MB | `ladder-measure` · `ladder.zstd.payment` |
| … after (+ SORTED) | 11.1 MB | `ladder-measure` · `ladder.sorted.payment` |
| … its rows in runs of 8 or more: before | 67.5 % | `film5-sort` · `film5.sort.payment.share_of_rows_in_runs_of_8_or_more.before` |
| … after | 14.5 % | `film5-sort` · `film5.sort.payment.share_of_rows_in_runs_of_8_or_more.after` |
| … sorted with each month's blank rows kept together (the counter-test): the fare | 59.0 MB | `film5-sort` · `film5.sort.fare.with_the_blank_rows_last` |
| … the payment type | 5.1 MB | `film5-sort` · `film5.sort.payment.with_the_blank_rows_last` |
| Payment type alone, PLAIN | 390.0 MB | `one-column` · `one_column.none.plain` |
| … with a DICTIONARY | 9.5 MB | `one-column` · `one_column.none.dictionary` |
| … sorted, in RUNS | 193 KB | `one-column` · `one_column.none.runs` |
| … written PLAIN as int8: bytes a value (Parquet has no 1-byte integer: INT32) | 4.0 | `film5-boards` · `film5.narrow_plain.int8_bytes_a_value` |
| Narrowing the payment type from int64 to int8, alone (Snappy): before | 8.21 MB | `narrow-alone` · `width_alone.snappy.int64` |
| … after | 8.17 MB | `narrow-alone` · `width_alone.snappy.int8` |
| March's pickup times as text, alone, no compression: PLAIN | 95.4 MB | `film5-dictionary` · `film5.dictionary.march.none.plain.bytes` |
| … pyarrow's DEFAULT dictionary (it gives up at its limit: the glossary) | 92.0 MB | `film5-dictionary` · `film5.dictionary.march.none.default.bytes` |
| … the dictionary kept WHOLE | 62.6 MB | `film5-dictionary` · `film5.dictionary.march.none.whole.bytes` |
| … with Snappy: PLAIN | 22.0 MB | `film5-dictionary` · `film5.dictionary.march.snappy.plain.bytes` |
| … with Snappy: the dictionary kept WHOLE | 22.3 MB | `film5-dictionary` · `film5.dictionary.march.snappy.whole.bytes` |
| March's pickup times sorted, as DELTAS (no compression) | 11.3 MB | `delta` · `delta_march.none.delta` |
| What deltas save under ZSTD (pyarrow's default level): March's times sorted | 60.0 % | `film5-boards` · `film5.delta_order.sorted.zstd.delta_saves` |
| … in the file's order | −2.2 % | `film5-boards` · `film5.delta_order.file_order.zstd.delta_saves` |
| … in a random order | 16.0 % | `film5-boards` · `film5.delta_order.random.zstd.delta_saves` |
| Snappy → ZSTD level 3, the typed store | 772.0 MB | `bench-run` · `bench.zstd3.bytes` |

DuckDB's reads of several columns move from run to run (ten-run ranges in the notebook), and the one-day read with
the cast moves with the number of threads too: the film's 342.2 MB is the median of ten
runs at DuckDB's default, all 16 threads (one run of it, 342.9 MB,
was × 4.6 the year's read); a later run read 344.3 MB at 16
threads (× 4.6), 289.2 MB at 4 threads (× 3.9) and
267.7 MB at one (× 3.6) — medians of five,
section 13.4. The first three agents' stores read only a few megabytes for one day, and the exact figure moves from
run to run (section 13.5). The money in the video's opening ($5 a terabyte, 40 screens every 5 minutes) is ASSUMED
and labelled so; seconds are the film run's, on its machine.

## Glossary

- **Type** — what a column's values ARE (a timestamp, a decimal, an 8-bit integer), not how they are written.
- **Cast** — converting a value's type inside a query (`CAST(t AS DATE)`). On a TEXT column, a cast in the filter
  hides the filter from the row groups' min/max: nothing is skipped.
- **Dictionary encoding** — each distinct value stored once, then a small index a row. Helps only when values repeat.
  pyarrow, the writer here, gives up on a row group's dictionary once it holds 1,048,576 bytes
  of values ("1MB", `dictionary_pagesize_limit`) and writes the rest of that row group PLAIN.
- **Run-length encoding (RLE)** — a run of equal values stored once, with its length. Needs order.
- **Delta encoding** — each value stored as its difference from the one before. Pays most on sorted times and ids.
- **Compression (Snappy, ZSTD)** — a second layer on top of the encodings: it sees only bytes.
- **The ladder** — one change, one rebuild, one number: how to know what each change bought.

## Retrieval: two questions

1. Why can a filter with a cast on a text column skip nothing?
   <details><summary>Answer</summary>The footer keeps each row group's smallest and largest TEXT. The engine cannot tell
   from those what the cast will produce, so every row group might hold the day: every group is read.</details>
2. Why did narrowing an integer save almost nothing once a dictionary was in place?
   <details><summary>Answer</summary>The dictionary had already replaced each value with an index of at most three
   bits; the declared width (64 or 8 bits) is no longer what is stored.</details>

**Transfer.** A billion web visits keep the country as text and a visitor id that is new on almost every row. Which
column does a dictionary help, and which does it not?
<details><summary>Answer</summary>The country: few values, endlessly repeated. Not the visitor id: nearly every value is
distinct, so the dictionary holds nearly every value once and each row still needs its index: nothing to save. (The
lesson's March pickup times, 44.1 % distinct, are the middle case: a dictionary kept
whole saves 34.4 % before compression and nothing after it —
22.3 MB with Snappy, against 22.0 MB
plain; pyarrow's default, which gives up on a dictionary at the limit in the glossary, saved
3.5 % before compression.)</details>

## In this folder

| | |
| --- | --- |
| `dseai-C01-L03-types-and-encodings.ipynb` | the lesson's notebook (sample: July 2025 · full: the year, as the film) |
| `lib/lesson_tools.py` | its instrument and `prepare()` (re-builds the legacy store and the six agents' stores) |
| `lib/film5_tools.py` | the measurements of the notebook's section 13 (the corrected film's) |
| `figures-film.json` | every figure the film's run printed (section 13's under `film5`; the moving figures of sections 1 to 12 are the first cut's run, the corrected film's own under `film5.measured_again`) |
| `lab/` · `solutions/` | the lab, its tests, its worked solution |
| `ai/` | the ticket, the legacy loader, what the agents wrote, the trial record, the audit checklist |

Previous: [Lesson 2 — Inside the file](../L02-inside-the-file/) · Next: [Lesson 4 — Sort order is a decision](../L04-sort-order/)
