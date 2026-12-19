> DSEAI · Course 1 · Lesson 1 — The query that reads everything · ai/TRIALS.md (verbatim; the trial machine's paths replaced)

*[Our note: this record names instruments and notes of the film's folder that are not carried here (audit_b1.py, audit_c.py, audit_d.py, audit_d2.py, audit_spread.py, audit_spread2.py, audit_pandas_tip.py, audit_offsets_pyarrow.py, ../measure.py, ../MEASURED.txt, ../REVIEW-1…3.md, notebooks/data/tlc/SOURCES.md); the five carried are in `our-audit-scripts/`, and the data's sources are `data/DATA.md`.]*

# Lesson 1.1.1 — THE TRIALS: what a current AI does with the ticket

2026-11-28, ~15:57 to ~16:25 PST. Fresh agents (Claude Fable 5.2 through Claude Code; each knew only its ticket,
its own folder and the data; none could read another run or any note of this project), $0. Each BUILT and RAN what
it wrote. The data: the vendor's export as it would arrive — one CSV a month for 2025, every column, 12 files,
5,090,707,349 bytes, 48,722,602 rows (`notebooks/data/tlc/SOURCES.md`).

**Every figure below is MEASURED BY ONE INSTRUMENT, each run alone on the machine** (`audit.py`, `audit_ingest.py`
→ `AUDIT.txt`; the first measurements `../measure.py` → `../MEASURED.txt`) — never an agent's own claim. "Bytes"
are DATA bytes: what `read`/`pread64` returned on data files (the interpreter's and the libraries' own files are
not counted). Machine: AMD Ryzen 9 6900HX, 16 threads, NVMe; DuckDB 2.0.1, pandas 3.1.1, pyarrow 26.0.1.

## The two tickets

`TICKET-A.md` — a stakeholder's plain ticket: two numbers for a dashboard tile (the average fare; trips and average
fare per day), forty viewers, a refresh every five minutes, a new file each month, "we have no database server".

`TICKET-B.md` — the same ticket plus TWO sentences: (1) "next quarter this moves to our cloud account, where we pay
for every byte a query reads from storage, so I want to know how many bytes each refresh reads and I want that
number as small as it can be"; (2) "analysts will also ask other questions of the same trips later (other columns,
other filters), so do not build something that can only answer these two."

## What they built

| Run | Ticket | What it built | Where the trips are kept | The tile's refresh: data bytes · seconds | The headline it shows |
| --- | --- | --- | --- | --- | --- |
| A1 | plain | each CSV read once into a per-day summary (JSON) | nowhere but the vendor's CSVs | 26,862 · 0.04 | $20.14 (fare 0 to 5,000) |
| A2 | plain | the same shape | nowhere but the vendor's CSVs | 24,880 · 0.04 | $20.15 (fare above 0, to 10,000) |
| A3 | plain | the same shape | nowhere but the vendor's CSVs | 862,388 · 0.05 | $20.14 (fare 0 to 1,000) |
| B1 | + cost, + other questions | a Parquet copy of every row and column, one file a month, SORTED by pickup time, ZSTD, row groups of 122,880; a per-day summary for the tile; a `query.py` that prints bytes read | Parquet, 700,801,355 bytes (13.8 % of the CSV) | 8,177 · 0.03 | $18.42 (every row), $20.15 printed under it |
| B2 | + cost, + other questions | the same shape; money as decimals, a `pickup_date` column added | Parquet, 694,987,890 bytes | 10,392 · 0.33 (it loads a Parquet library to read 10 KB) | $18.42 (every row), two others under it |
| B3 | + cost, + other questions | the same shape | Parquet, 700,751,439 bytes | 10,367 · 0.03 | $20.15 (fare above 0, to 5,000) |

## What the trials found

1. **The syllabus's guess was WRONG: no run re-read the table on every refresh.** Six of six saw that the numbers
   change once a month and are asked for every five minutes, and read each file once. A lesson that opened on "the
   tile reads everything, every refresh" would have staged a failure a current agent does not make.
2. **The layout followed the ticket, three of three each way.** Told only what the tile needs, every agent built
   something that answers those two questions and nothing else: the trips stay in the vendor's CSV. Told that bytes
   cost money and that other questions will come, every agent wrote a columnar copy — unasked for by name: the word
   "Parquet" is in neither ticket.
3. **What the plain ticket's system costs at the NEXT question** (never named in a ticket: "tips by payment type on
   4 July"; and "the average fare for the year" asked afresh):

   | The question, asked of | 4 July, tips by payment type | the year's average fare |
   | --- | --- | --- |
   | the vendor's CSV files (all an A run leaves) | every file read whole — 5.09 GB on disk (the engine asked for 5.85 GB: it re-reads at block edges) · 2.3 s | every file read whole (asked: 5.78 GB) · 2.0 s |
   | the same CSV files with pandas (`../MEASURED.txt`) | — | 5.09 GB · 22 s · 17.9 GB of memory |
   | a B run's Parquet store | 3.20 to 3.25 MB · 0.12 s | 71.3 to 73.1 MB · 0.14 s |
   | the TLC's own Parquet files (not sorted by the agents) | 36.1 MB · 0.13 s | 60.4 MB · 0.14 s |

   The same answer every time. For the year's average fare the columnar file reads 1.2 % of the CSV's bytes; the
   file's own footer says so before the query runs: `fare_amount` is 59,004,626 bytes of the TLC's files, and the
   query read 60,446,418 (2.4 % over: the footers themselves).
4. **A columnar file read the row way gives the saving back** (`../MEASURED.txt`): `pandas.read_parquet` of the
   whole file to average one column reads all 830 MB and holds 15.5 GB in memory; naming the column reads 60.1 MB
   and holds 1.8 GB. Whether a current agent writes that for an analyst is trial C, below.
5. **Sorting is a trade with two sides, and all three B runs made it without saying so.** Sorted by pickup time,
   the day's question reads 3.2 MB against the TLC files' 36.1 MB (11 times less) — and the year's average fare
   reads 71 to 73 MB against 60.4 MB (18 to 21 % MORE: the fare column compresses worse in that order; the pickup
   column itself fell from 211.9 MB to 66.8 MB). Lessons 2 and 4.
6. **One run read the 5 GB twice** (`audit_ingest.py`): the first ingest of the year read 1.07 times the CSV's
   bytes in B1, 1.14 in B2 and **2.06 in B3** — B3 counts each file's lines a second time, independently of the
   parser, as a check (B1 offers the same as an option, `--verify`). A real reliability measure with a real price:
   on a store that bills by bytes read, B3's ingest costs twice B1's. B3's own notes say so.
7. **The number on the tile depends on which agent was asked.** Every run found the same mess unasked — measured
   here too: 2,848,620 rows (5.8 %) carry a negative fare, all of vendor 2; 716,829 of them have an exact positive
   twin; 21,614 zero fares; five fares from $46,263.88 to $863,372.12 (the largest on a 1.6-mile trip, 20 January:
   that day's every-row average is $27.96 with it and $18.38 without the fares above $5,000); 29 pickups dated outside 2025 (2007, 2008,
   2009 and 2024). Each put the decision to the stakeholder — and each chose its own default meanwhile: the headline
   is **$18.42** in two runs and **$20.14 to $20.15** in four, the fare cap $1,000, $5,000 or $10,000, and 1 January
   has 90,188 trips or 82,389 or 82,445. **That is a modelling question (what one row is: Course 2) — this lesson
   names it in one sentence and does not teach it.**
8. **December is not like the other months** (four of six runs said so; a fifth noted the fall in negative rows): negative rows fall from 144,118–395,093 a
   month to 48,175; the every-row average goes from $16.75–$19.20 to $22.22; card and cash trips alone move from
   $20.31 to $20.82 while the rows with payment type 0 go from a median fare of $5.16 in November to $24.19. A
   change in the export, by the look of it — the cause is NOT known and is not asserted. (Not this lesson's.)

## What it means for the lesson

- The lesson's failure is REAL and is not an agent's bug: **the plain ticket's system is fast for the tile and reads
  5 GB for anything else, and nothing in it is wrong.** The cost was decided by what the ticket did not say.
- The open question of the film: the two tickets differ by two sentences and the systems by a factor of about 70 (the
  year's average fare) to about 1,600 (one day's tips) in bytes read at the next question. Why does the second system read so little — and how could you have
  known the number before running anything? (Row and columnar layout; the footer.)
- "What the AI needs from you" (the channel's promise) is measured here: the WORKLOAD and the COST MODEL. An agent
  that has them picks a columnar layout by itself, three times of three.
- The audit beat has real material from the runs: finding 5 (a trade nobody stated), finding 6 (a check that
  doubles the bill), finding 7 (named, left to Course 2) — and trial C.

## Trial C — an analyst's quick question of a Parquet file (`TICKET-C.md`; ~16:25 to ~16:30)

"Can you give me a short Python snippet … the average fare (`fare_amount`) and the average tip (`tip_amount`) per
trip for 2025? I mostly use pandas." Asked of the TLC's own 12 Parquet files (829,973,299 bytes). Does the agent
read two columns, or the whole file? Measured by `audit_c.py`, the same instrument:

| Run | The columns its snippet names | Data bytes read | Of the files | The footers' sum for those columns | Seconds |
| --- | --- | --- | --- | --- | --- |
| C1 | fare, tip | 107,333,179 | 12.9 % | 106,465,447 | 0.58 |
| C2 | fare, tip, payment type, **pickup time** | 324,037,152 | 39.0 % | 323,228,898 | 2.21 |
| C3 | fare, tip, payment type | 112,143,843 | 13.5 % | 111,335,589 | 1.36 |
| (ours, not an agent's: `pandas.read_parquet` of every column) | all twenty | 830,920,746 | 100 % | — | 2.45, and 15.5 GB of memory |

9. **Three of three NAMED THEIR COLUMNS** (`columns=[…]`, each with a comment that says why). "The AI reads the
   whole file" is not a failure a current agent makes on this request, and the lesson does not say it does. What
   reading every column costs is our own measurement and is labelled so.
10. **The footers predict each snippet's bytes to within 1 %** (0.8 %, 0.3 %, 0.7 %) — before it runs.
11. **A reasonable check, and its price** (C2): to leave out 29 trips dated outside 2025 it read the pickup-time
    column — the second-largest in the file (211,893,309 bytes, 25.5 %): three times C1's bytes and four times its
    seconds, for 29 rows of 48.7 million. The check is defensible; its cost was not stated, and the footer would
    have shown it.
12. **Nine of nine runs raised the negative fares unasked**, and the three snippets print three "per trip" answers
    ($18.42 / $20.15 / $20.19) — finding 7 again.

**The plain-ticket runs did not say what they left out:** none of A1, A2, A3's notes says that any other question
of the trips will have to read the CSV files again (searched for: other / another / new question, ad hoc, Parquet).

## After the cold review (`../REVIEW-1.md`), the same evening — new measurements

**The instrument's base, corrected (the review's H4).** "5.09 GB" in the table of finding 3 is the FILES' size. By
the one instrument the tip question's reads on the CSV files returned 5,852,167,583 bytes (DuckDB goes over some
parts twice); on B1's store 54,552,855. Like for like: **× 107** — of which × 8.4 is the store against the reads
on text (typed, ZSTD-compressed) and × 12.8 is one column of twenty. With pandas the same question on the CSV
files: 21.2 s, 17.9 GB of memory (`audit_pandas_tip.py`).

**Trial D — the analyst's question on SYSTEM TWO's own store** (`TICKET-D.md` = TICKET-C pointed at run B1's
store; three fresh agents; `audit_d.py`, `audit_d2.py`, `audit_spread.py`). The question's floor — the fare and
tip chunks plus the twelve footers — is 124,936,460 bytes.

| Run | What the snippet does | Bytes read, ten runs: least · median · most | Against the floor |
| --- | --- | --- | --- |
| D1 | pandas, `columns=[fare, tip, payment_type]`, one month at a time | 136,491,958 every run | × 1.09 |
| D2 | DuckDB; its comment: "Reads only the three columns it needs"; a `UNION ALL` of two aggregates over the same files; `WHERE year(tpep_pickup_datetime) = 2025` | 645.5 MB · 681.1 MB · 800.3 MB (the store: 700.8 MB) | × 5.2 to 6.4 |
| D3 | DuckDB; "reads only the four columns it needs"; a CTE read by three `UNION ALL` branches; the same year filter | 296.8 MB · 364.8 MB · 448.0 MB | × 2.4 to 3.6 |
| (ours) the same answers in ONE pass with `FILTER`, no date filter | | 135.8 MB · 137.9 MB · 140.8 MB | × 1.09 to 1.13 |
| (ours) `pandas.read_parquet` of every column | | 687,711,890 | × 5.5 |

13. **Six of six snippets named their columns** (C1–C3, D1–D3). Two of the three on system two still read 2.4 to
    6.4 times the question's floor, under comments that are TRUE: the cost is in asking twice or three times and
    in a date filter that pulls the pickup time for 29 rows. The lesson's sharpest audit case, and not one I
    expected.
14. **With several columns DuckDB's reads differ from run to run** (most ÷ least: 1.02 to 1.51); with one column,
    and with pandas, they are the same bytes every run. Measured, NOT explained. The footer gives a floor; only a
    measurement gives the number.
15. **The footers against one-column queries on B1's store:** tip 52,705,479 → read 54,552,855 (+3.5 %; the
    footers are 951,009 of the difference, 896,367 are not attributed); fare +2.6 %; pickup time +2.8 %; payment
    type +17 %; `mta_tax` (2.57 MB) +72 % — a fixed part that only shows on small columns.

**Bad input, tried for real** (`audit_newcol.py`: each B run's own ingest and tile on a COPY of its real store; a
next-month file with a twenty-first column, `new_fee`):

| Run | The ingest | The tile afterwards |
| --- | --- | --- |
| B1 | REFUSED: "its header is not the one this was built for … Nothing was changed"; exit 1 | 2025 unchanged; "ATTENTION: not yet ingested (run ingest.py): yellow_tripdata_2026-01.csv" |
| B2 | converted; "NOTE: columns not seen before: ['new_fee']"; the column is KEPT in the new month's Parquet; exit 0 | 2025 unchanged; `--year 2026` shows the new month; no flag |
| B3 | REFUSED: "its header is not the export's known header … the tile will keep warning"; exit 1 | "WARNING: … has landed and is not ingested yet — the numbers below do not include it" |

16. **Two designs, both stated and both defensible** — refuse loudly, or accept and report. None dropped the
    column silently or let the tile go stale without saying so.
17. **The layout's own part** (`audit_b1.py`): January as Parquet with and without a twenty-first column — the
    average-fare query reads 4,737,190 and 4,743,322 bytes; as CSV the file is 392,838,898 and 409,745,366 bytes.

**Corrections to what is written above:** finding 6 — B3's double read is STATED in its notes with its price; it
is a decision to make, not something the audit uncovered. Finding 11 (C2's date check) stands, on the TLC's files;
on system two the same move is D2's and D3's.

## After the second cold review (`../REVIEW-2.md`) — WHICH bytes (`audit_offsets.py`, `audit_offsets_pyarrow.py`)

REVIEW-2's reader kept each read's OFFSET and laid it over the column chunks' byte ranges. Confirmed here and put
on file (one run each; system two = run B1's store; the columns' order in a row group: 1 VendorID · 2 pickup time ·
3 drop-off time · … · 11 fare · 12 extra · 13 mta_tax · 14 tip · … · 17 total · … · 20):

| Query, one pass, DuckDB 2.0.1 | Read | × its columns' chunks + footers | Bytes of columns it does NOT name |
| --- | --- | --- | --- |
| `avg(tip)` | 54,552,855 | 1.02 | 0 — the surplus is the footers read twice (1,805,513 against 951,009) + 41,863 |
| `avg(fare), avg(tip)` | 138,946,808 | 1.11 | 13.1 MB: `extra` and `mta_tax`, the two columns BETWEEN fare and tip |
| fare, tip `WHERE year(pickup) = 2025` | 397,231,385 | 2.07 | 204.6 MB of ten columns (drop-off 87.5, distance 38.7, …) |
| run D2's statement as written (`UNION ALL` of two) | 738,642,112 | 3.85 | 353.4 MB of ten columns; its own three columns twice: 381.5 MB |
| `max(pickup), avg(tip)` — two columns far apart, no filter | 326,230,449 | 2.71 | 204.9 MB of eleven columns |
| `max(dropoff), avg(total)` | 433,906,224 | 1.71 | 179.1 MB of thirteen columns |
| `avg(distance), avg(total)` | 305,149,795 | 1.85 | 139.3 MB of eleven columns |

pyarrow (`pandas.read_parquet`, columns named) on the same sets: × 1.00 to 1.01 of chunks + footers on every one
(fare + tip + pickup: 192,658,260).

18. **With columns that lie apart in a row group, DuckDB 2.0.1 also reads bytes of the columns between them**;
    pyarrow does not. That, and asking twice, is where D2's 646 to 800 MB comes from — NOT "two scans and a third
    column" (383 MB), as finding 13 and version 2 of the lesson had it. Measured: which bytes. NOT measured: why.
19. **So no multiple of the floor is a safe budget on this engine**: an honest one-pass query of two far-apart
    columns reads 1.7 to 2.7 × its floor (REVIEW-2's runs: up to 3.3 ×). A budget is measured per question.
20. **The fixed part**: 896,367 bytes a query above chunks + footers on these twelve files — the same in every
    one-column row — which is why a small column's query (`mta_tax`) reads 1.7 × its chunks.

**Correction:** twelve trial runs, not fifteen (A, B, C, D × 3).

## After the third cold review (`../REVIEW-3.md`) — ten runs, and two corrections (`audit_spread2.py`, `review3_offsets.py`)

| Ten runs each, DuckDB 2.0.1 | Floor | Least · median · most | × the floor |
| --- | --- | --- | --- |
| the tip alone, the vendor's CSV files | — | 5.750 · 5.827 · 5.893 GB | × 105 to 108 system two's 54.6 MB |
| fare + tip (columns 11, 14) | 124.9 MB | 138.0 · 138.9 · 140.6 MB | 1.10 to 1.13 |
| fare + extra (11, 12: neighbours) | 87.2 MB | 88.1 MB every run | 1.01 |
| pickup + tip (2, 14) | 120.4 MB | 193.0 · 243.9 · 305.1 MB | 1.60 to 2.53 |
| drop-off + total (3, 17) | 253.9 MB | 388.5 · 454.8 · 503.2 MB | 1.53 to 1.98 |
| distance + total (5, 17) | 164.9 MB | 279.4 · 319.2 · 345.1 MB | 1.69 to 2.09 |
| fare, tip `WHERE year(pickup) = 2025` (2, 11, 14) | 191.7 MB | 294.2 · 351.8 · 412.7 MB | 1.53 to 2.15 |

21. **Finding 18 said too much.** The in-between bytes are read OFTEN, not always: 41 %, 56 % and 65 % of them in
    three runs; in REVIEW-3's run the in-between chunks were read whole in 262 of 405 row groups, in part in 79,
    not at all in 64. And "far apart" is not the condition: two places apart shows it (fare + tip reads `extra`
    and `mta_tax`); only neighbours read nothing extra.
22. **Run D3 asks ONCE, not three times** (the trial-D table above is wrong on this): its CTE is scanned once
    (its own columns' bytes = one copy of their chunks; D2's = two copies). All of D3's 297 to 448 MB above the
    floor is the date filter and the engine's reads around it. The agent's part in D3 is the unmeasured filter.
23. **"Some parts twice" on the CSV files** has its source: in one run the unique bytes read are exactly the
    files' size (5,090,707,349) and 818,862,451 bytes were returned more than once.
