# DSEAI · Course 1 — Data Systems First Principles: the course map

**Core · needs:** working Python and SQL, basic Git and the command line · **4 modules, 16 lessons** · about five weeks
at 8 to 10 hours a week.

**The course's promise.** Every query has a cost you can predict before you run it: the bytes it must read, the rows it
must move, the memory it must hold. This course teaches where that cost comes from — how the data is laid out and how
the engine plans — so that a slow or expensive query is a thing you diagnose, not a thing you wait for.

**A learner who finishes can** diagnose why a query is slow from its plan and the table's layout · design a
partitioning and sort layout for a stated workload · benchmark two layouts and defend the cheaper one with measured
scan cost.

**The data:** the NYC TLC's yellow-taxi trips (`../data/DATA.md`). Most lessons read the year 2025 — 48.7 million
trips in twelve monthly Parquet files; a lesson that says so on its page reads the same table five years back, 2021
to 2025 — 198.8 million trips in 60 files. One trips table for the whole course, so what you learn of its mess
compounds.

## [Module 1 — Where the bytes are](M1-where-the-bytes-are/)

*A query's first cost is what it must read. The file's layout decides that before the SQL is written.*

| # | Lesson | The video's title | The promise | Video | Lab | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | [The query that reads everything](M1-where-the-bytes-are/L01-the-query-that-reads-everything/) | **Two Sentences in Your AI Prompt Could Cut Reads 100×** | find the least a question must read before anything runs, and measure what it really reads | VIDEO: (added at upload) | [lab](M1-where-the-bytes-are/L01-the-query-that-reads-everything/lab/) | film corrected and passed 2026-12-03 · lab built |
| 2 | [Inside the file](M1-where-the-bytes-are/L02-inside-the-file/) | **Will Your AI Agent Catch the 8 Rows Tripling a Day's Reads?** | read a Parquet footer, predict which row groups a filter opens, and fix a file that cannot skip | VIDEO: (added at upload) | [lab](M1-where-the-bytes-are/L02-inside-the-file/lab/) | film passed 2026-11-29; its corrected cut (film 5) passed 2026-12-02 · lab built |
| 3 | [Types and encodings](M1-where-the-bytes-are/L03-types-and-encodings/) | **Why Your One-Day Query Can Read More Than the Whole Year** | choose a column's type from what queries ask, shrink a column without changing a value, and measure what each change bought | VIDEO: (added at upload) | [lab](M1-where-the-bytes-are/L03-types-and-encodings/lab/) | corrected film passed 2026-12-02 · lab built |
| 4 | [Sort order is a decision](M1-where-the-bytes-are/L04-sort-order/) | **Sort Your Table for One Query; Another Can Read 44× More** | design a sort key for a stated pair of queries, and name in bytes what the losing one pays | VIDEO: (added at upload) | [lab](M1-where-the-bytes-are/L04-sort-order/lab/) | film passed 2026-11-29, corrected 2026-12-02 · lab built |

## [Module 2 — Partitions and files](M2-partitions-and-files/)

*A partition is a promise about where rows are. A broken promise is a wrong answer, and a promise too fine is a slow one.*

| # | Lesson | The video's title | The promise | Video | Lab | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | Partition pruning | — | — | — | — | film passed · lab in production |
| 6 | Too many small files | — | — | — | — | film passed · lab in production |
| 7 | Skewed keys | — | — | — | — | film passed · lab in production |
| 8 | Which time? | — | — | — | — | film passed · lab in production |

## [Module 3 — What the planner does with your SQL](M3-what-the-planner-does/)

*SQL says what you want. The plan says what will happen. Read the plan.*

| # | Lesson | The video's title | The promise | Video | Lab | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | Reading a plan | — | — | — | — | film passed · lab in production |
| 10 | Joins and their order | — | — | — | — | film passed · lab in production |
| 11 | Estimates | — | — | — | — | film passed · lab in production |
| 12 | What defeats pushdown | — | — | — | — | film passed · lab in production |

## [Module 4 — From bytes to money](M4-from-bytes-to-money/)

*A design is judged on correctness, latency, cost and failure behaviour — with numbers.*

| # | Lesson | The video's title | The promise | Video | Lab | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 13 | A cost model you can compute | — | — | — | — | film passed · lab in production |
| 14 | Precompute or scan | — | — | — | — | film passed · lab in production |
| 15 | Bigger than memory | — | — | — | — | film passed · lab in production |
| 16 | Benchmarking honestly | — | — | — | — | film passed · lab in production |

## How to take a lesson

1. Watch the video (its link is on the lesson's page).
2. Open the lesson's notebook and run it in **sample** mode (July 2025, or the sample the lesson's page names): the same
   code as the film, on a small part of its data.
3. Do the lab: predict before you run, audit the AI's system, fix it, prove it with the tests.
4. Compare with the solution. Keep the cheat sheet.
