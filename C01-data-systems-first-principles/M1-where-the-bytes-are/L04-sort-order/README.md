# DSEAI · Course 1, Data Systems First Principles · Lesson 4, Sort order is a decision

**Module 1, "Where the bytes are" · version `c01-l04-v1`**

| | |
| --- | --- |
| **Video** | **Sort Your Table for One Query; Another Can Read 44× More** — VIDEO: (added at upload) |
| **Notebook** | [`dseai-C01-L04-sort-order.ipynb`](dseai-C01-L04-sort-order.ipynb) — every number in the video comes from it |
| **Lab** | [`lab/`](lab/) — "Two keys, four cells, one loser", about 50 minutes |
| **Data** | the NYC TLC's own Parquet files of 2025 — [the TLC's page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) · `python data/get_data.py --sample` ([data/DATA.md](../../../data/DATA.md)) |
| **One page to keep** | [CHEATSHEET.md](CHEATSHEET.md) |

**The promise.** Design a sort key for a stated pair of queries, and say in bytes what the losing one pays.

**The one idea.** A sort makes the min/max ranges narrow in its first key's column, and in any column that follows it
closely, row by row: the drop-off time was never sorted, yet one drop-off day, 4 July, opens
3 of the 397 row groups of the file sorted by pickup time. A column
that does not follow the key — the zone — keeps its full range in every row group. So, of these two orders, each serves
one query and abandons the other — and the abandoned one inherits the bill. What decides is runs × bytes, the
WORKLOAD, and the workload is the engineer's to state.

## Chapters

CHAPTERS: (added at upload)

## The three outcomes

After this lesson you can:

1. **design** a sort key for a stated pair of queries;
2. **diagnose** which query a sort order serves and which it abandons — from the footer;
3. **benchmark** two orders on the whole workload, and state the loser's cost.

## What the AI did

Sam's message (two queries hit the table all day; make both read less) went to six fresh agents. The three never told
how often each query runs all saw the trade-off, each chose a side — and none asked the one question that decides it.
With Sam's own dashboard query, all three of their tables made the dashboard dearer
(7.3 MB to 13.2 MB, from 3.5 MB), and two of them
read more with their own query too. The third, run A1, also rewrote the dashboard to open one monthly file: with its
own query it reads 1.4 MB (1 of its
13 files), less than today's; it is dearer only with Sam's query
(9.8 MB). The three told (bytes are billed; one copy; the dashboard 500 times a day, the airport
page 50) built day folders sorted by zone — and rewrote the dashboard's query: run as Sam writes it, it opens all
366 files and reads 6.9 to
7.0 times what it did. [`ai/`](ai/): the messages, what each agent wrote, the trial record, the audit checklist.

## Key numbers, and where they come from

Measured by the lesson's notebook on ONE table — the 2025 trips, one Parquet file, written in five orders
(`make_layouts.py`) and, for the corrected film, a sixth (day, then zone, then time: `make_layout_film3.py`) — with
pyarrow through pandas `filters=` (the same bytes every run on the same file; DuckDB's move and are printed as ten-run
ranges). A full run of the notebook re-builds the trial runs' tables with each agent's own script: A1, A2 and A3's come
out 2 to 138 kilobytes different from the film's (of about 1 GB each; their sorts leave rows that tie in no fixed
order — the likely cause, not tested here), and their figures by up to 0.2 % — the same at every digit this page shows.
B2's and B3's files differ by one byte, every read of them the same.
`figures-film.json` holds every figure of the corrected film's run; its DuckDB ranges (shown nowhere in the film) were
taken over from the first film's run, not run again. The last rows are the correction's (section 10 of the notebook).

| What | The film's run | Notebook cell · figure |
| --- | --- | --- |
| The table: trips (lesson 2's 8 strays quarantined) | 48,722,594 | `table` · `table.trips` |
| Row groups (122,880 rows each) | 397 | `table` · `table.row_groups` |
| As delivered — one day (4 July): bytes read | 3.5 MB | `grid` · `grid.delivered.day.read` |
| As delivered — the airport page (JFK, the year): bytes read | 372.8 MB | `grid` · `grid.delivered.jfk.read` |
| … row groups it opens | 397 | `grid` · `grid.delivered.jfk.groups` |
| Sorted by time — one day | 2.5 MB | `grid` · `grid.time.day.read` |
| Sorted by time — JFK | 322.3 MB | `grid` · `grid.time.jfk.read` |
| Sorted by zone — one day | 156.1 MB | `grid` · `grid.zone.day.read` |
| … row groups it opens | 141 | `grid` · `grid.zone.day.groups` |
| Sorted by zone — JFK | 21.3 MB | `grid` · `grid.zone.jfk.read` |
| One day, by zone against as delivered | × 44 | `ratios` · `ratios.zone_day_over_delivered_day` |
| The file sorted by zone against by time | +31.1 % | `ratios` · `ratios.zone_file_growth_pct` |
| Row groups a day opens, on average over 2025 — by time (PREDICTED from the footers) | 2.1 | `year` · `year.time.day_groups_mean` |
| … by zone | 131.8 | `year` · `year.zone.day_groups_mean` |
| A day of reads (500 dashboards + 50 airport pages) — as delivered | 20.41 GB | `workload` · `workload.orders.delivered.total` |
| … sorted by time | 17.38 GB | `workload` · `workload.orders.time.total` |
| … sorted by zone | 79.09 GB | `workload` · `workload.orders.zone.total` |
| … sorted by week, then zone | 10.76 GB | `workload` · `workload.orders.week_zone.total` |
| The airport page a month — ASSUMED $5/TB, a table 1,000× larger | $2,795.79 | `money` · `money_assumed.airport_month` |
| A drop-off day (4 July) on the file sorted by PICKUP time — row groups it opens | 3 | `film3-follow` · `film3.dropoff.time.groups` |
| … bytes read | 3.3 MB | `film3-follow` · `film3.dropoff.time.read` |
| Timestamps: distinct values in a row group — sorted by time | 44.7 % | `film3-timestamps` · `film3.timestamps.time_distinct_share_both` |
| … sorted by zone | 95.8 % | `film3-timestamps` · `film3.timestamps.zone_distinct_share_both` |
| Run A1's OWN dashboard query (4 July), on its own table: bytes read | 1.4 MB | `film3-own` · `film3.own_queries.runA1.day` |
| Day, then zone, then time (two row groups a day) — a day of reads | 10.66 GB | `film3-candidate` · `film3.day_zone.check.day_new` |
| … queries that read more than today (4 July) | 0 | `film3-candidate` · `film3.day_zone.losers` |

The run counts (500 and 50 a day) are ASSUMED (Sam's second message), the dashboard priced on 4 July.

## Glossary

- **Sort key** — the columns a table's rows are ordered by: the first key decides; the second sorts only INSIDE the first.
- **Row-group range** — a row group's min and max of a column, in the footer. A sort narrows the first key's ranges,
  and those of a column that follows it closely, row by row.
- **Workload** — each query, its filter as people write it, and how often it runs.
- **Runs × bytes** — what a day of a workload reads; the measure that decides between orders.
- **The loser** — the query a candidate order makes read MORE than today; name it, with its factor, next to the choice
  — if there is one. One more order, day, then zone, then time, cut into two row groups a day, has none on this
  workload priced on 4 July (10.66 GB a day, against
  20.41 GB today); but by the footers its dashboard reads more than today's on
  1 day of
  365, 2025-01-31
  (1.10 × today's).
- **Compound order** — e.g. week, then zone: a coarse first key gathers each week's rows, the second narrows zones
  within it. Whether a row group stays inside one week depends on where the groups are cut: agent A3 cut at each
  week's end; the lesson's file, cut every 122,880 rows, did not.

## Retrieval: two questions

1. Why does a sort on time do nothing for a filter on zone?
   <details><summary>Answer</summary>Sorted by time, every row group holds about a day of trips from all over the city:
   its zone range is 1 to 265 (in 397 of
   397 groups), so the footer says "maybe" for any zone, and every group is read. The zone does
   not follow the time.</details>
2. Why did the zone-sorted file grow by 31 %?
   <details><summary>Answer</summary>The two timestamp columns (406.7 MB →
   750.4 MB). Sorted by time, a row group holds about a day (median
   22 hours) and many of its times repeat
   (44.7 % distinct); sorted by zone, a row group's times spread over
   weeks (median 1,059 hours) and few repeat
   (95.8 % distinct) — more distinct values to store. Not the order:
   inside a row group of one zone the PICKUP times are in order
   (305 of the 305
   such groups), and that chunk is still × 1.92 a time-sorted
   group's pickup chunk. (Measured on these files: pyarrow 26.0.1, its default encoding — a
   dictionary, kept in every one of these chunks — then ZSTD, row groups of 122,880 rows. At another row-group size
   the dictionary may not hold: not measured here.)</details>

**Transfer.** An orders table: support looks up one customer's orders all day; finance sums one week each Monday.
Which order would you choose, and what would you write down before choosing it?
<details><summary>Answer</summary>By customer (support runs far more often), unless finance's weekly scan is the larger
bill — so first write the workload: each query, its filter, its runs a day; price runs × bytes for each candidate,
and name finance's query as the loser, with its factor.</details>

## In this folder

| | |
| --- | --- |
| `dseai-C01-L04-sort-order.ipynb` | the lesson's notebook (sample: July 2025 · full: the year, as the film) |
| `lib/lesson_tools.py` · `lib/make_layouts.py` | its instrument and `prepare()`; ONE table written in five orders |
| `lib/film3_tools.py` · `lib/make_layout_film3.py` | the corrected film's section 10: its instrument; the sixth order (day, zone, time) |
| `figures-film.json` | every figure the corrected film's run printed (DuckDB's ranges taken from the first film's run) |
| `lab/` · `solutions/` | the lab, its tests, its worked solution |
| `ai/` | the messages, what the agents wrote, the trial record, the audit checklist |

**What the notebook writes.** Everything it builds goes under `work/<mode>/` (deletable): the six layouts of the table
and the AI trial runs' tables. Sample mode: about 1 GB (measured). Full mode: about 12 GB (measured: the six layouts
6.1 GB — the five of `make_layouts.py` 0.87 to 1.15 GB each, `table.file_bytes` in `figures-film.json`, the sixth
0.97 GB —, the six trial runs' tables 6.3 GB), and about 22 GB of memory at its peak
(measured).

Previous: [Lesson 3 — Types and encodings](../L03-types-and-encodings/) · Next: [Lesson 5 — Partition pruning](../../M2-partitions-and-files/L05-partition-pruning/)
