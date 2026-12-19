# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · LAB: "Two keys, four cells, one loser"

**A guided build, about 50 minutes.** Start: [`dseai-C01-L04-lab.ipynb`](dseai-C01-L04-lab.ipynb).
The worked answer: [`../solutions/`](../solutions/) — open it after you have tried.

## The message, as you receive it

> **From Sam (analyst).** Hi — our 2025 taxi trips table is one Parquet file (as the data arrived). Two queries hit
> it all day: (1) the dashboard: for one day — say 4 July 2025, by pickup time — the number of trips and the average
> tip for each payment type; people pick any day of the year. (2) The airport page: for JFK pickups
> (`PULocationID = 132`), over the whole year, the number of trips and the average `total_amount` for each month. Both
> feel slower than they should. Can you rewrite the table so these queries read less? I mostly use pandas. Thanks!

The provided system — written for this lab in the shape of the trial agents' answers
([`../ai/what-they-did/`](../ai/what-they-did/)) — is a re-layout (`layout.py`), the two queries (`queries.py`) and a
check that prices a candidate on the workload (`check.py`). **Three defects are PLANTED in it** — a silent correctness
bug, a cost problem, a wrong price. **None of the six trial agents made them:** all six handed their filters to the
reader, none dropped rows on the fare, and the three told the counts priced a day as runs × bytes; what they missed is
the lesson's (the video, [`../ai/`](../ai/)). The workload, ASSUMED as in the video: the dashboard 500 times a day, the
airport page 50.

## The data

Today's table: the TLC's monthly files as ONE Parquet file, as delivered, row groups of 122,880 rows
(`make_table.py`). **Sample mode** (the default): July 2025. **Full mode**: the year (the video's table also kept
lesson 2's eight strays apart; the lab's does not).

## Steps

The queries stay in pandas / pyarrow, handed the table's PATH — why: "What done means".

1. The two candidates: by pickup time; by zone, then time. **Predict** how many row groups one day opens by zone.
2. The table of four: two orders × two queries, measured.
3. The workload decides: runs × bytes. **Predict** a day of reads on the zone order.
4. A compound key: week, then zone. **Predict** its day.
5. The audit: the three defects; fix them in the `%%writefile` cells, run those cells AND the cell under them again
   (it reloads the three modules), then steps 1–4.
6. The decision written down: the workload, the candidates, the choice, the LOSER with its factor.
7. Run the tests.

## What "done" means

- `python -m pytest -q tests` passes (from this folder; the notebook's last cell runs it). What the 43 tests hold
  the system to — the contract (the lab notebook states it too):
  - **Each query reads through pyarrow** (pandas `read_parquet`, `pyarrow.parquet` or `pyarrow.dataset`), **handed
    the table's path (a string), not an open file, with ordinary reads of the table at the path it is given** (no
    `memory_map=True`, no copy, no link: the byte counter, `bytes.py`, counts every read, copy and map of that file
    under any name the query makes — a map as read whole; an open Python file is read through Python's buffer, its
    footer charged as data). **Not through DuckDB as it comes**: its Parquet prefetching adapts from run to run, so
    the same query reads other bytes each time (measured, six runs each, the year's tables: the airport page 11.0 to
    15.6 MB on the zone order and 334 to 715 MB on today's table; one thread does not steady it), and neither the
    tests' budget nor the check can price that. (With `SET disable_parquet_prefetching = true` DuckDB's reads repeat
    and the tests take them; the lab's queries stay in pandas, as Sam's are.)
  - **`write_sorted(table, out, keys, group=122880)` changes the ORDER and nothing else.** It writes ONE Parquet file at
    `out` (the tests make `out`'s folder): every column of today's table, in its order, with its type (timestamps in
    the same unit); every row, every value unchanged (an order-free fingerprint of every column, and of every row,
    against today's table); every row group carrying the min and max of the columns the queries filter on (the pickup time, the zone), in every layout; sorted by `keys` — a list of DuckDB SQL expressions over the table's columns (a column,
    or `date_trunc('week', tpep_pickup_datetime)`), each ascending; rows that tie may stay in any order. Asked by
    time; by zone, then time; by week, then zone, then time. Every row group holds `group` rows but the last (asked
    with 122,880 and with 61,440: DuckDB cuts row groups in multiples of 2,048 rows). Written onto an `out` that
    exists, it holds THAT call's source in the order of THAT call's keys, in row groups of THAT call's `group` —
    every call writes, whatever `out` holds (the tests write one `out` three times — today's table less its last
    day by zone, today's table by zone, today's table by time —, write one `out` with two group sizes, and make the
    same call twice with another file put at `out` in between). `table` itself is left as it was: its bytes, its
    time, its mode, and no file beside it.
  - **`answer(name, table, day="2025-07-04", zone=132)` answers like a direct query** for the day or the zone it is
    given — the dashboard on 4 and 31 July, the airport page for zones 132 and 161 —, on today's table and on both
    sorted tables. It returns `{payment type or month: (trips, average)}`. The tests ask no other name.
  - **Each query hands its WHOLE filter to the reader**: the dashboard on the time order
    (both days) and the airport page on the zone order (both zones) read at most 0.5 % more DATA — the bytes below the
    file's footer — than the same query written in the tests (its three columns, its filter handed to pandas
    `filters=`), and at least half as much. The footer is not counted: a pyarrow dataset reads it once more than
    pandas, and on the year's file it is about 1 MB. Every pyarrow reader we measured that is handed the
    table's PATH (twenty-one ways: pandas `filters=`, `pq.read_table`, `pyarrow.dataset`, row groups chosen from the footer,
    batches, buffered streams, …) read the SAME data to the byte in sample and in full mode, but one that skips a
    column the footer proves it need not read (less): the 0.5 % is all the room there is (DuckDB with prefetching
    disabled reads up to 0.44 % more). An extra column is refused: each of the seventeen others adds more than 0.5 %
    on at least one of the two days or the two zones (the least, `improvement_surcharge` on zone 161: + 0.8 %;
    `store_and_fwd_flag` adds only 0.4 % on zone 132 of the year and is caught on zone 161, + 1.8 %). The 0.5 % is a
    measured room with a thin margin on both sides — 0.06 % above DuckDB without prefetching, 0.3 % below the
    thinnest extra column (0.02 % on tables pyarrow writes).
  - **`check(candidate, today, workload)`**, `workload = {name: (query, runs a day)}` with any names and any whole
    counts of one or more — one query or more, a query under two names — (the tests use `{"board": ("dashboard", 7), "jfk": ("airport", 3)}`,
    `{"am": ("dashboard", 5), "pm": ("dashboard", 2)}` and `{"jfk": ("airport", 3)}`), returns `day_now` and
    `day_new`: the sum over the workload of runs × the bytes the query reads (with its defaults) on that table —
    every read of the table's file, its footer too, as `bytes_of_python` counts them (the provided `bytes_read`
    does) —, within 2 % (the reads must be the same bytes every run); and `losers`: `{name: new / now}` for EVERY name whose query reads
    more bytes on the candidate than on today's table, and for no other. It measures when it is called — it keeps
    nothing between calls, and prices a day with the queries as they are when it is called: step 5 changes the
    QUERIES under the same tables (one test changes a copy's queries between two calls and asks the price to follow;
    another calls it three times in a row and counts, by the kernel's own count, `/proc/self/io`, that each call reads
    the tables again — where that file cannot be read that test is SKIPPED, and says so). Candidates: the time order, the zone order (the dashboard
    a loser many times over), today's table itself (no loser), today's table with half of 4 July's trips loaded a
    second time (the dashboard reads a little more, the airport page a hair more — about 1 % on July, 0.1 % on the
    year: both are losers), and one path holding the time order, then the zone order. The losers the tests expect
    are the ones they measure with your own queries.
- On the provided system, 13 of the 43 tests FAIL. That is the starting point.
- Step 6 written: the choice and its loser, in bytes.

## Needs

Linux with `strace` (`apt-get install strace` on Debian/Ubuntu). See `START-HERE.md`.
Sample mode (measured on our machine): the tests take about 55 seconds and write about 0.8 GB under `$TMPDIR`
(else `/tmp`); they build today's table and thirteen more from it. Full mode (measured on our machine, 16 threads,
61 GB): DuckDB takes up to 80 % of the memory it is given: measured in a unit capped at 24 GiB, about 3 minutes and
20 GB of memory; capped at 16 GiB, 2 minutes 15 seconds and 15 GB (a cold review's run, before the last tests were
added). 10.4 GB under `$TMPDIR`; set `TMPDIR` to a disk. pytest keeps the last
three runs' folders under `$TMPDIR`: about 2.5 GB in sample mode, 31 GB in full mode; delete them when you are done.
