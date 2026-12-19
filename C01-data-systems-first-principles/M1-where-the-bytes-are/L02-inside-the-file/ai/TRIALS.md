> DSEAI · Course 1 · Lesson 2 — Inside the file · ai/TRIALS.md (verbatim; the trial machine's paths replaced)

*[Our note: `../lesson.ipynb` is this lesson's notebook (`dseai-C01-L02-inside-the-file.ipynb` in the lesson's folder) and `notebooks/data/tlc/yellow-2025/` is `data/tlc/yellow-2025/` here. Finding 3's "BEFORE writing the query" is not recorded: what the agents left (replies, snippets, helper files) shows that all three read the footers, not in which order; and run B1's reply names 2009 and 2007 only (B2 "2007–2009", B3 "2007, 2008 or 2009"). `../lesson_tools.py` is `../lib/lesson_tools.py` here.]*

# Lesson 1.1.2 — THE TRIALS: what a current AI does with the message

2026-11-29, ~16:45 to ~17:15 PST. Six fresh agents (subagents of a Claude Code session, general-purpose, the
session's model, Claude Opus 5.5; each knew only its message, its own folder and the data; none could read another
run or any note of this project), $0. Each WROTE and RAN its snippet. The words around each message:
`WRAPPER.md`. The data: the TLC's own Parquet files of 2025 (`notebooks/data/tlc/yellow-2025/`, 12 files,
829,973,299 bytes, 53 row groups, 48,722,602 trips).

**Every byte figure below is MEASURED BY ONE INSTRUMENT** (`../lesson_tools.py`: strace, the bytes data-file reads
returned, each with its offset; the lesson's notebook re-runs every snippet: `../lesson.ipynb`, cell `agents`) —
never an agent's own claim. A row group is "opened" when any byte of its pickup chunk was read.

## The two messages

`TICKET-A.md` — an analyst's plain message: a short pandas snippet, for one day (4 July 2025, by pickup time), trips
and the average tip by payment type, to rerun for other days.

`TICKET-B.md` — the same words plus TWO sentences: (1) the files move to storage that bills every byte a query reads,
so say how many bytes the snippet reads and make it small; (2) it will run for hundreds of different single days, so
it must stay small for any day.

## What they wrote

| Run | Message | What it wrote | Bytes read, 4 July (3 runs, one number) | Row groups opened (pickup · tip) | Looked at the footer? |
| --- | --- | --- | --- | --- | --- |
| A1 | plain | `pd.read_parquet(folder, columns=3, filters=[day])` | 35,515,638 | 6 · 6 of 53 | no (saw the 2007/2009 dates in the data) |
| A2 | plain | the same | 35,515,638 | 6 · 6 | no |
| A3 | plain | the same, 4 columns (drops negative totals as reversals) | 46,235,476 | 6 · 6 | no |
| B1 | + bill, + any day | its own reader over the footers: skip a group by min/max, read the pickup chunk, then payment + tip only where the day is; a byte counter | 29,931,859 (it said 29.9 MB) | 6 · 2 | yes: named the 2007–2009 stamps |
| B2 | + bill, + any day | the same shape, footers read once a session | 29,291,758 (it said 29,275,480) | 6 · 2 | yes: "six row groups … 15.7 MB of the 27 MB per day" |
| B3 | + bill, + any day | the same shape | 29,915,677 (it said 29.9 MB) | 6 · 2 | yes — and miscounted (below) |

## What the trials found

1. **The syllabus's guess — "a filter for one day reads every row group of a year" — was NOT what an agent wrote.**
   Six of six handed the filter to the reader. Filtering AFTER reading (three columns of every file, then a pandas
   mask) is measured in the notebook — 53 of 53 row groups, 265 MB, the same answer — as the principle's contrast,
   not as an agent's failure.
2. **Plain message: the right call, and no look inside the file — 3 of 3.** Each passed `filters=` to pandas; none
   mentions a footer, a row group or statistics (searched in each REPLY.md and snippet.py). ALL THREE SAW the
   strays in the data — "some junk dates going back to 2007/2009" (A1), "every file has a few stray ones (some
   dated 2009)" (A2), "a few files even hold pickups dated 2009" (A3) — and tied them only to which FILE a day's
   trips are in, never to what the reader must open (corrected after REVIEW-1, H2: the first draft said two). They
   describe the result as the cost: "It reads only three columns and only the rows for that day" (A1, its reply),
   "only the matching rows and the three columns we need are loaded" (A2, its snippet's comment), "Reading the
   folder with a filter costs nothing extra" (A3, its reply). Measured: the reader opened six row groups — 6,291,456 rows — to
   keep 88,185; FOUR of the six hold no trip of that day.
3. **The two sentences made every agent open the footers — 3 of 3.** Each read the row groups' min/max BEFORE writing
   the query, found the stray timestamps (2007, 2008, 2009) that widen six groups, and wrote a reader of its own that
   reads the pickup chunk first and the two other columns only where the day really is: 29.3 to 29.9 MB against the
   plain snippets' 35.5 (a sixth less). Their own byte counters agree with the instrument.
4. **The workaround keeps the cause.** On the files as they are (read-only to the agents), each B snippet still
   reads the pickup chunks of the four empty groups. All three said why, and all three recommended rewriting the
   data: B2 sorted by pickup time with smaller row groups (all 20 columns kept; its July test file: 39 row groups);
   B1 and B3 a copy with ONE FOLDER A DAY holding THREE columns of the twenty (365 folders) — a copy that answers this
   question and no other (the next question needs the files again: lesson 1's first finding, again).
5. **A number that is plausible and wrong.** B3's reply: "29 trips have nonsense dates such as 2007, 2008 or 2009."
   Measured: 8 trips are dated 2007 to 2009; 29 are dated outside 2025 — the other 21 are New Year's Eve 2024, in
   January's file, within a day of their month (`figures.json` → `strays`). B1 and B2 gave no count.
6. **The data mess named by every run** (not this lesson's): payment type 0 (39 % of that day's rows), cash tips not
   recorded, negative rows (A3 dropped them, the others kept them) — so A3's table differs from the others'.
