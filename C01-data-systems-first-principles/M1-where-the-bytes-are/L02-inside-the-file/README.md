# DSEAI · Course 1, Data Systems First Principles · Lesson 2, Inside the file

**Module 1, "Where the bytes are" · version `c01-l02-v1`**

| | |
| --- | --- |
| **Video** | **Will Your AI Agent Catch the 8 Rows Tripling a Day's Reads?** — VIDEO: (added at upload) |
| **Notebook** | [`dseai-C01-L02-inside-the-file.ipynb`](dseai-C01-L02-inside-the-file.ipynb) — every number in the video comes from it |
| **Lab** | [`lab/`](lab/) — "One day, opened", about 45 minutes |
| **Data** | the NYC TLC's own Parquet files of 2025 — [the TLC's page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) · `python data/get_data.py --sample` ([data/DATA.md](../../../data/DATA.md)) |
| **One page to keep** | [CHEATSHEET.md](CHEATSHEET.md) |
| **Needs** | Linux with `strace`. Sample mode (July 2025): July's file (67 MB), about 0.25 GB in `work/`, a minute or two on our machine. Full mode (the year, as the film): the 830 MB download, about 2.0 GB in `work/`, at most 6.6 GB of memory (page cache included), 190 s — measured on one run on our machine |

**The promise.** Read a Parquet file's footer, predict which row groups a filter opens before anything runs, and find
the eight trips that make a one-day question open pieces of the year that hold nothing of that day.

**The one idea.** A reader skips a row group only when the footer's minimum and maximum say "certainly not here".
pyarrow, the reader measured here, skips rows by the row group: a whole group, or none of it. One wrong date
stretches a group's range across most of a year; then the statistics can only say "maybe", and the group is read.
The fix belongs where the file is written.

## Chapters

CHAPTERS: (added at upload)

## The three outcomes

After this lesson you can:

1. **read** a Parquet file's footer: its row groups and their minimum and maximum;
2. **diagnose** a filter that cannot skip what it should, and why;
3. **predict** which row groups a filter opens — from the footer alone, before anything runs.

## What the AI did

Sam's message, plain, to three fresh agents: all three handed the filter to the reader (`read_parquet(filters=…)`),
the right thing — and none read the footer (no footer, row group or statistic in their notes or code). The same
message plus two sentences (bytes are billed; hundreds of days): all three opened the footers, found the stray
dates, and wrote a reader of their own. None could fix a
file it may only read. [`ai/`](ai/): the tickets, what each agent wrote, the trial record, the audit checklist.

## Key numbers, and where they come from

Measured by the lesson's notebook on the TLC's twelve files of 2025 (pyarrow 26.0.1, DuckDB
2.0.1, pandas 3.1.1, Python 3.14.4). "Bytes read" = what a
process's reads returned on data files (strace). A row group is TOUCHED when any byte of its pickup chunk was
returned. File sizes are of the rows that remain after the quarantine, written by pyarrow with zstd and every other setting
at its default (`make_layouts.py`'s own call), only the row order and the row-group size varied; against "the base" = the
city's order in its own row groups of 1,048,576 rows (the small groups:
122,880). `figures-film.json` holds every figure of the film's run. Three entries in it, under `film5`
(`passed_record`, `taken_from_the_passed_record`, `measured_again_equal`), are the film notebook's own check of every
figure against the record of the film's first cut: that check is not carried in this notebook (its header says why),
so your run does not write them.

| What | The film's run | Notebook cell · figure |
| --- | --- | --- |
| Trips in 2025, in twelve files | 48,722,602 | `table` · `table.trips` |
| The files (FILE SIZE) | 830.0 MB | `table` · `table.file_bytes` |
| Row groups in the year | 53 | `table` · `table.row_groups` |
| Rows in a row group, at most | 1,048,576 | `table` · `table.rows_per_group_most` |
| One group's pickup chunk, on average | 4.0 MB | `table` · `table.pickup_chunk_mean` |
| 4 July: trips that day | 88,185 | `measure-day` · `day.trips` |
| 4 July, filter AFTER reading (pandas): bytes read | 265.1 MB | `measure-day` · `day.after.read` |
| 4 July, filter AFTER reading: row groups touched | 53 | `measure-day` · `day.after.groups` |
| 4 July, filter handed to the reader (pyarrow): bytes read | 35.5 MB | `measure-day` · `day.pushed.read` |
| 4 July, filter handed to the reader: row groups opened | 6 | `measure-day` · `day.pushed.groups` |
| … of which hold none of the day | 4 | `six` · `six_summary.without_the_day` |
| Stray trips (dated 2007 to 2009) | 8 | `strays` · `strays.count` |
| Row groups those strays widened | 6 | `strays` · `strays.wide_groups` |
| Row groups a day opens, on average over 2025 (from the footers) | 5.76 | `predict-year` · `year_tlc.mean` |
| Empty row groups opened a day, on average — the TLC's files | 3.57 | `empty-opened` · `empty_opened.tlc.mean` |
| … after the strays are quarantined | 0.21 | `layouts` · `empty_opened.clean.mean` |
| 4 July after the quarantine: bytes read | 12.1 MB | `layouts` · `layouts.clean.read` |
| 4 July, sorted, groups of 122,880 rows: bytes read | 3.4 MB | `layouts` · `layouts.sorted.read` |
| File size, the city's order in its groups of 1,048,576 rows (the base) | 818.4 MB | `film5-size` · `film5.size.bytes.city_large` |
| File size, the city's order in groups of 122,880 | 901.5 MB | `film5-size` · `film5.size.bytes.city_small` |
| … larger than the base by | 10.2 % | `film5-size-figures` · `film5.size.vs_city_large.city_small` |
| File size, sorted by pickup time, groups of 1,048,576 | 758.4 MB | `film5-size` · `film5.size.bytes.sorted_large` |
| … against the base (a minus sign: smaller) | −7.3 % | `film5-size-figures` · `film5.size.vs_city_large.sorted_large` |
| File size, sorted by pickup time, groups of 122,880 (the sorted layout) | 875.2 MB | `film5-size` · `film5.size.bytes.sorted_small` |
| … larger than the base by | 6.9 % | `film5-size-figures` · `film5.size.vs_city_large.sorted_small` |
| No dictionary for the two time columns: the city's order, small groups, larger than that write's base by | 0.05 % | `film5-size-no-time-dictionary` · `film5.size_no_time_dictionary.vs_city_large.city_small` |
| No dictionary for the two time columns: sorted, small groups, against that write's base (a minus sign: smaller) | −10.2 % | `film5-size-no-time-dictionary` · `film5.size_no_time_dictionary.vs_city_large.sorted_small` |
| pyarrow, the eight days of the prediction check: pickup chunks fetched whole | 47 | `film5-whole-figures` · `film5.whole_chunks.by_reader.pyarrow.fetched_whole` |
| … fetched in part | 0 | `film5-whole-figures` · `film5.whole_chunks.by_reader.pyarrow.fetched_in_part` |
| The footer check: bytes it reads for the year | 0.8 MB | `check-run` · `footer_check.tlc.read` |
| The footer check: row groups it flags | 6 | `check-run` · `footer_check.tlc.flagged` |

pyarrow's reads of these files are the same bytes every run; DuckDB's vary (the notebook prints a ten-run range).

**The price of the sorted layout came with the small groups, not the sort — with this writer's defaults.** Sorted by
pickup time in the large groups, the files are −7.3 % against the base; the
city's order in small groups is +10.2 %; sorted in small groups (the lesson's
layout) +6.9 %. Most of the small groups' cost is one default: pyarrow's
dictionary on the two time columns. Written again with no dictionary for those two (every other setting the same),
small groups in the city's order cost +0.05 % against
that write's own base, and the sorted layout in small groups is
−10.2 % against that same base
(−13.3 % against the base above). These figures hold for one writer, one codec and these
files; the notebook measures no other sort key and no other writer.

## Glossary

- **Row group** — a slice of up to 1,048,576 rows of these files; inside it, each column is one chunk. pyarrow
  26.0.1, the reader measured here, skips rows by the row group: a whole group, or none of it.
  (Each data page of these files also carries its own minimum and maximum in its header: DuckDB
  2.0.1 opens the same row groups and can skip a page inside them by those; pyarrow decodes every
  page of each chunk it reads in a group it opens.)
- **Statistics** — the footer keeps, for every chunk, its minimum and maximum (and null count).
- **Predicate pushdown** — handing a filter to the reader, which compares it with each group's min and max before
  reading the group. Outside the range: skipped, certainly. Across it: read, maybe.
- **Stray** — a trip whose pickup time is more than a day outside its file's month (here: 8, dated 2007 to 2009).
- **Quarantine** — moving such rows to a file of their own, counted and reported, never deleted.
- **Footer check** — a test that reads only the footers of a file as it lands and flags any group whose range leaves
  the file's month by more than a day (this repository's copy also flags a group whose chunk has no minimum and
  maximum).

## Retrieval: two questions

1. Which two statistics let a reader skip a row group?
   <details><summary>Answer</summary>The column's minimum and maximum in that group (from the footer). A group is
   skipped when the filter's range lies entirely outside [min, max].</details>
2. Why can one wrong date make a row group unskippable for most of the year?
   <details><summary>Answer</summary>The minimum is that wrong date; the group's range now runs from it to the
   group's last trip, and every day inside that range overlaps it — the statistics can only say "maybe".</details>

**Transfer.** Sensor readings are written in the order devices upload them; a device offline for a week uploads a week
late. A query asks for one hour. What does the footer tell you before it runs, and what would you check when each file
lands?
<details><summary>Answer</summary>Each group's time range: a late upload widens the ranges of the groups it lands in,
so the hour opens them all. Check each landing file's group ranges against its expected window (a footer-only check),
and quarantine or re-sort late rows where the file is written.</details>

## In this folder

| | |
| --- | --- |
| `dseai-C01-L02-inside-the-file.ipynb` | the lesson's notebook (sample: July 2025 · full: the year, as the film) |
| `lib/lesson_tools.py` · `lib/make_layouts.py` | its instrument and `prepare()`; the two rewrites (clean, sorted) |
| `figures-film.json` | every figure the film's run printed |
| `lab/` · `solutions/` | the lab, its tests, its worked solution |
| `ai/` | the messages, what the agents wrote, the trial record, the audit checklist |

Previous: [Lesson 1 — The query that reads everything](../L01-the-query-that-reads-everything/) · Next: [Lesson 3 — Types and encodings](../L03-types-and-encodings/)
