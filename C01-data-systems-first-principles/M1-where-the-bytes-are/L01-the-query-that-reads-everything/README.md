# DSEAI · Course 1, Data Systems First Principles · Lesson 1, The query that reads everything

**Module 1, "Where the bytes are" · version `c01-l01-v1`**

| | |
| --- | --- |
| **Video** | **Two Sentences in Your AI Prompt Could Cut Reads 100×** — VIDEO: (added at upload) |
| **Notebook** | [`dseai-C01-L01-the-query-that-reads-everything.ipynb`](dseai-C01-L01-the-query-that-reads-everything.ipynb) — every number in the video comes from it |
| **Lab** | [`lab/`](lab/) — "The next question", about 50 minutes |
| **Data** | the NYC TLC's yellow-taxi trips of 2025 — [the TLC's page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) · `python data/get_data.py --sample --csv` ([data/DATA.md](../../../data/DATA.md)) |
| **One page to keep** | [CHEATSHEET.md](CHEATSHEET.md) |

**The promise.** By the end you can find the least a question must read before anything runs, measure what a query
really reads — and write the two sentences in a ticket that decide whether an agent builds a system whose next
question reads about six gigabytes or fifty-five megabytes.

**The one idea.** A query's first cost is the bytes it must read, and the file's LAYOUT decides them. In a row layout
one column's values are scattered through the whole file, so a scan passes through everything; in a columnar layout
they sit together in column chunks, and the file's footer states each chunk's size.

## Chapters

CHAPTERS: (added at upload)

## The three outcomes

After this lesson you can:

1. **measure** the bytes a query reads, not only its seconds;
2. **explain** why a scan of a row layout passes through every column and a scan of a columnar layout need not;
3. **predict** the floor of a question over every row — the chunks of the columns it needs, plus the footers — from
   the file itself, and **diagnose** how far above that floor a measured query is, and why.

## What the AI did (the course's difference)

Two tickets for the same dashboard tile, given to fresh AI agents, three times each
([`ai/tickets/`](ai/tickets/)): the plain one, and the same plus two sentences (bytes are billed; analysts will ask
other questions). Told only what the tile needs, every agent kept the trips in the vendor's CSV; told the two
sentences, every agent built a columnar copy. Neither system is broken — until the next question.
What each agent really wrote is in [`ai/what-they-did/`](ai/what-they-did/), the trial record in
[`ai/TRIALS.md`](ai/TRIALS.md), and the checklist used to audit them in [`ai/AUDIT.md`](ai/AUDIT.md).

## Key numbers, and where they come from

Measured by the lesson's notebook on the whole year 2025 (DuckDB 2.0.1, pyarrow 26.0.1, pandas 3.1.1, Python 3.14.4;
AMD Ryzen 9 6900HX with Radeon Graphics, 16 threads, NVMe). "Bytes read" is ONE quantity everywhere: what a process's `read` calls
returned on data files (strace) — never a file's size, which is labelled FILE SIZE. `figures-film.json` is the film's
record: the figures of the notebook's first run, and under `full7` the measurements added when the film was corrected
after a claims audit (the notebook's section 16). Where the film says a figure as a range, the table gives the range
of those runs, not one run's; run the notebook in `full` mode to get yours.

| What | The film's run | Notebook cell · figure |
| --- | --- | --- |
| Trips in 2025 (yellow taxis) | 48,722,602 | `table` · `table.trips` |
| The vendor's twelve CSV files (FILE SIZE) | 5.09 GB | `table` · `table.csv_file_bytes` |
| System two's Parquet files (FILE SIZE) | 700.8 MB | `table` · `table.two_file_bytes` |
| One tile refresh, system one (run A1) | 26,862 bytes | `tiles` · `tiles.A1.bytes` |
| One tile refresh, system two (run B1) | 8,177 bytes | `tiles` · `tiles.B1.bytes` |
| The next question (average tip) on the CSV files — bytes read, least of 16 runs (1 to 16 threads) | 5.73 GB | `full7-csv` · `full7.csv.least` |
| … most of the 16 runs | 5.92 GB | `full7-csv` · `full7.csv.most` |
| … over what the files hold: least of the 16 runs | × 1.13 | `full7-csv` · `full7.csv.over_files_least` |
| … over what the files hold: most of the 16 runs | × 1.16 | `full7-csv` · `full7.csv.over_files_most` |
| The same question on the Parquet files — bytes read | 54.6 MB | `tip-two` · `tip_two.read` |
| … the ratio, CSV reads over the Parquet read: least of the 16 runs | × 105 | `full7-csv` · `full7.csv.over_two_least` |
| … most of the 16 runs | × 109 | `full7-csv` · `full7.csv.over_two_most` |
| … the format: the CSV files' size over the Parquet files' size | × 7.3 | `full7-csv` · `full7.csv.format_file_sizes` |
| … the layout: the Parquet files' size over what the question read from them | × 12.8 | `full7-csv` · `full7.csv.layout` |
| The same question with pandas, the whole year as one table (all twenty columns): peak memory in GB, least of 4 runs | 18.7 | `full7-pandas` · `full7.pandas.whole_peak_gb_least` |
| … most of the 4 runs (GB) | 19.0 | `full7-pandas` · `full7.pandas.whole_peak_gb_most` |
| … with only the tip column loaded (`usecols`): peak memory in GB, most of 5 runs | 1.7 | `full7-pandas` · `full7.pandas.usecols_peak_gb_most` |
| … and what `usecols` still reads: every byte of the files | 5.09 GB | `full7-pandas` · `full7.pandas.usecols_read` |
| Average fare: the FLOOR (fare chunks + footers) | 72.2 MB | `one-column` · `one_column.fare_amount.floor` |
| Average fare: what DuckDB read | 73.1 MB | `one-column` · `one_column.fare_amount.read` |
| … the footers, as read, over their size (all twelve files) | × 1.9 | `full7-footers-read` · `full7.footers_read.over_their_size` |
| "Average fare and tip": the floor | 124.9 MB | `snippets` · `question.floor` |
| Snippet D2 (asks twice, filters on the date): least of ten runs, 16 threads | 643.5 MB | `snippets` · `snippets.D2.least` |
| Snippet D2: most of ten runs, 16 threads | 807.9 MB | `snippets` · `snippets.D2.most` |
| One honest pass: least of ten runs, 16 threads | 133.8 MB | `one-pass` · `one_pass.least` |
| One honest pass: most of ten runs, 16 threads | 140.1 MB | `one-pass` · `one_pass.most` |
| The byte budget (1.5 × the floor, above the most an honest pass read) | 187.4 MB | `budget` · `budget.budget` |
| A 21st column, January alone (its rows in place): how much its footer grew | 3,468 bytes | `full7-new-column` · `full7.new_column.footer_grew` |
| … what the average-fare query reads MORE: twice that | 6,936 bytes | `full7-new-column` · `full7.new_column.parquet_read_more` |
| … January's CSV file with that column: how much it grew | 4.6 % | `full7-new-column` · `full7.new_column.csv_file_growth` |
| One day's tips (a range on the pickup time), system two, each day of 2025 once: least | 2.19 MB | `full7-one-day` · `full7.one_day.least` |
| … most | 7.73 MB | `full7-one-day` · `full7.one_day.most` |
| Rows with a negative fare | 5.8 % | `mess` · `mess.negative_fare_share` |

Figures of several columns read by DuckDB, and DuckDB's reads of the CSV files, move from run to run and with the
thread count: the ten-run ranges above were taken at 16 threads, the CSV's 16 runs at 1, 4, 8 and 16. They are one
sitting's runs; a busier machine has read somewhat more (which is why the film says "about 1.1 to 1.2" of the files).
One column's reads, pyarrow's reads and the footers do not move. The 21st column's figures are January's alone, as the film
says ("in our test"): the notebook does not measure other months; a check of the same test on each month alone found
some reading about twice their footer's growth more, one the same, and some LESS — the fare chunks the same and the
new column's chunks unread in every one. One day's
tips: each day once, in this sitting (the film says "a few megabytes", its card "under 10 MB"). The money in the film
is ASSUMED ($5 per terabyte read; cell `money`) and labelled so on screen.

## What it needs

Measured on our machine. **Data** (`data/get_data.py`; the downloads' sizes and SHA-256 checked): sample mode, 67 MB
downloaded and July's CSV export written beside it, about 0.5 GB of disk; full mode, 830 MB downloaded, about 6 GB of
disk with the year's CSV export. **Disk** in `work/`: about 0.2 GB (sample),
2.0 GB (full), and in full mode under 1 GB more for a moment while the new-column cells run (the notebook's
"How to run it" gives the figure). **Memory**: full mode
needs about 18 GB (cell `readers` loads every column of the year's
Parquet files once), and the two whole-year pandas cells (about 19 GB) run only where 24 GB are
available — the notebook's "How to run it" says how it decides. **The lab**: see its README's "Needs".

## Glossary

- **Row layout** — each record's values stored together (a CSV line). One column's values are scattered through the file.
- **Columnar layout** — each column's values stored together, in **column chunks** (Parquet, ORC).
- **Row group** — a slice of rows of a Parquet file; inside it, each column is one chunk.
- **Footer** — the end of a Parquet file: its schema, its row groups, every chunk's place and compressed size, and
  statistics (min, max, nulls).
- **Floor** — the least a question over every row must read, if it reads every value of the columns it needs: their
  chunks, plus the footers. An engine may read more (every DuckDB query this lesson holds against its floor did).
- **Bytes read** — what the process's `read` / `pread64` calls returned on data files. Not the files' size; not the
  seconds.
- **Byte budget** — a test that fails when a question reads more than a limit set from a MEASURED honest query, with room.

## Retrieval: two questions

1. Why must a scan of a row layout pass through every column?
   <details><summary>Answer</summary>One column's values are scattered through the file, one in every row, with the
   other values between them; no stretch of the file holds only that column.</details>
2. Where in a Parquet file do you find the floor of a question over every row?
   <details><summary>Answer</summary>In the footer: each column chunk's compressed size — add the footers themselves.
   It is a floor: the engine may read more (here, the footers nearly twice over, and some of the bytes lying between
   far-apart columns).</details>

**Transfer.** A 200-column events table arrives as JSON lines; a dashboard needs three columns. Which layout is it in,
and what goes in the ticket?
<details><summary>Answer</summary>A row layout. The ticket states the workload — which columns, how often, what else
will be asked — and how reading is billed.</details>

## In this folder

| | |
| --- | --- |
| `dseai-C01-L01-the-query-that-reads-everything.ipynb` | the lesson's notebook (sample: July 2025 · full: the year, as the film) |
| `lib/lesson_tools.py` | its instrument (strace byte counts, footers, reads laid over chunks) and `prepare()` |
| `figures-film.json` | the film's record: the notebook's first run, and under `full7` the corrected film's measurements |
| `lab/` · `solutions/` | the lab, its tests, its worked solution |
| `ai/` | the tickets, what the agents wrote, the trial record, the audit checklist |
| `work/` | what the notebooks build on your machine (git-ignored; safe to delete) |

Previous lesson: — (the course's first) · Next: [Lesson 2 — Inside the file](../L02-inside-the-file/)
