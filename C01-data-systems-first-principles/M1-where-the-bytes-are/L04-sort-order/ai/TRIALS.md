> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · ai/TRIALS.md (verbatim; the trial machine's paths replaced)

*[A note from the repository, not part of the record: `../lesson_tools.py` is `../lib/lesson_tools.py` here.]*

# Lesson 1.1.4 — THE TRIALS: what a current AI does with "make both queries read less"

2026-11-29, ~18:20 to ~19:20 PST. Six fresh agents (subagents of a Claude Code session, general-purpose, the session's
model, Claude Opus 5.5; each knew only its message, its own folder and the table; none could read another run or any
note of this project), $0. Each WROTE a new table, RAN its code, and replied. The words around each message:
`WRAPPER.md`. The table: `table/trips.parquet` (a hard link to `../layouts/delivered/trips.parquet`: the TLC's 2025
yellow-taxi trips as they were delivered, lesson 1.1.2's eight strays quarantined, one file, 397 row groups of
122,880 rows, 902,165,972 bytes; unchanged afterwards — `table.sha256`).

**Every byte figure below is MEASURED BY ONE INSTRUMENT** (`../lesson_tools.py`: strace, the bytes the data files'
reads returned) with **Sam's own two queries as his message states them** (`../lesson.ipynb`, cells `queries` and
`agents`: pandas `read_parquet` on the table's folder or file, the day filtered on `tpep_pickup_datetime`, JFK on
`PULocationID`) — never an agent's own claim. Where a run changed how the queries must be WRITTEN (a folder per day),
its own way is measured beside it.

## The two messages

`TICKET-A.md` — the analyst's plain message: the table, the two queries that hit it all day (the dashboard: one day's
trips and average tip by payment type; the airport page: JFK's trips and average total by month over the year),
"both feel slower than they should — can you rewrite the table so these queries read less?"

`TICKET-B.md` — the same words plus: (1) storage will bill every byte a query reads: measure, for EACH query, the bytes
before and after; (2) only ONE copy of the table; the dashboard runs about 500 times a day, the airport page about 50.

## What they built

| Run | Message | Layout | Bytes, Sam's dashboard (4 July) | Bytes, Sam's airport page | A day at 500 + 50 |
| --- | --- | --- | --- | --- | --- |
| (the table as delivered) | | one file, arrival order, 397 groups | 3,536,515 | 372,772,177 | 20.4 GB |
| A1 | plain | 13 monthly files, day → zone → time, groups cut at each day and ≤ 16,384 rows (3,439) | 9,784,305 | 55,597,648 | 7.7 GB |
| A2 | plain | one file, zone BLOCKS (1, 132, 138 alone; the rest in three blocks) → time, 397 groups | 13,204,435 | 22,245,453 | 7.7 GB |
| A3 | plain | one file, ISO week → zone → time, groups never cross a week (405) | 7,344,758 | 84,012,344 | 7.9 GB |
| B1 | + bytes, one copy, 500/50 | one folder a pickup day (366 files), zone → payment → time inside, 8,192-row groups | 24,476,612 (opens 366 files) · its own query on the folder's date: 148,670 | 64,038,469 · its own: 37,330,069 | 15.4 GB · its own: 1.9 GB |
| B3 | + bytes, one copy, 500/50 | one folder a pickup day (366 files), zone inside, ~8,192-row groups | 24,892,887 (opens 366 files) · its own: 191,881 | 46,516,435 · its own: 31,284,204 | 14.8 GB · its own: 1.7 GB |
| B2 | + bytes, one copy, 500/50 | one folder a pickup day (366 files), zone → time inside, ~8,192-row groups, statistics on pickup and zone only, ZSTD 9 (~20 variants tried, ~50 min) | 24,502,181 (opens 366 files) · its own: 186,871 | 43,537,043 · its own: 30,686,174 | 14.4 GB · its own: 1.6 GB |

Every run's answers equal the table's (the agents checked; the notebook's folder-filter reads return 88,185 and
2,062,455 rows, as the table does).

## What the trials found

1. **The syllabus's guess — "the two queries both read it whole" — is half true.** The table as delivered is nearly
   in pickup-time order, so the dashboard reads 3 of 397 row groups (3.5 MB); the airport page reads 397 of 397
   (372.8 MB). Every agent found this in its first measurement.
2. **The plain message: all three saw that one order cannot serve both — and each settled the trade-off by a weighting
   nobody gave it.** A2, verbatim: "One sort order can't be ideal for both "one day" and "one zone over the whole
   year"." Each built a COMPOUND order (A1 day → zone, A2 zone blocks → time, A3 week → zone) and each chose a side:
   A2 the airport page ("The dashboard reads a bit more than before", 2.5 → 11.1 MB by its counter); A1 and A3 the
   dashboard ("the dashboard was cheap and stays cheap", A1; "Week-then-zone was the only layout that helped the
   airport page without slowing the dashboard", A3 — judged by warm-cache milliseconds: its bytes doubled, 2.5 →
   5.2 MB by its own counter, 7.3 MB measured with Sam's query). **None asked which query matters more, or how often
   each runs** (searched in each REPLY.md). Measured with Sam's queries, all three land within 3 % of one another at
   500 + 50 a day (7.7 to 7.9 GB) — from 20.4.
3. **Told the workload, all three B runs went further — the same design, 3 of 3 — and changed the queries.** Each cut
   the table into a folder a day and sorted each day by zone (B2: "Day first, then location, serves both."); each
   rewrote the dashboard to filter on the FOLDER's date, not the pickup time. With their queries: 1.9, 1.6 and 1.7 GB a
   day. With Sam's dashboard as he wrote it (the pickup time), the same tables open all 366 files and read 24.5 to
   24.9 MB — seven times the table as delivered (3.5 MB). B2 and B3 said so (B3: "The dashboard only gets the saving
   if it filters on pickup_date, not on the pickup timestamp"; B2: "it opens every day's file and reads about 24.5 MB
   instead of 0.19 MB"); B1 did not mention it (corrected after REVIEW-1, H6: "use them as written" is A1's phrase, not B1's). The ticket asked every run for "the two queries to run on it", so the rewrite is what Sam asked for; what is audited is the query Sam ALREADY runs. B2 also found the workload's weight the right way
   round: "the airport page was about 90% of today's bill".
4. **A layout's cost includes its footers.** A1 found that one file of 3,400 small row groups carries a ~10 MB footer
   and split it by month; B1 and B3 found the airport page reads 64 KB at the end of each of the 366 files (B3:
   "About 23 MB of the airport page's 26 MB is the footer of each daily file").
5. **Every rewrite is larger than the table as delivered** (902 MB): A1 1,081, A2 978, A3 1,093, B1 958, B2 1,005, B3 1,141 MB
   — the timestamps, no longer in order, compress less well (A2, A3 said so).
6. **The data mess named by every run** (not this lesson's): 21 trips dated 31 Dec 2024, payment type 0, cash tips not
   recorded, negative totals.
