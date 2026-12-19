> DSEAI · Course 1 · Lesson 3 — Types and encodings · ai/TRIALS.md (verbatim; the trial machine's paths replaced)

# Lesson 1.1.3 — THE TRIALS: what a current AI does with the ticket

2026-11-29, ~16:40 to ~17:50 PST. Six fresh agents (Claude Opus 5.5 through Claude Code, general-purpose subagents;
each knew only its ticket, its own folder, the legacy store, its loader and the vendor's CSV folder), $0. Each BUILT a
loader and RAN it over the year. Wrapper: `WRAPPER.md` (verbatim). The store they were handed: `legacy/store/`
(1,013,668,715 bytes; written by `legacy/load.py` — pandas' `read_csv(..., low_memory=False).to_parquet(...)`, its
defaults; sha256 of every file in `LEGACY-SHA256.txt`, checked unchanged afterwards).

**Every figure the lesson shows is measured by the lesson's notebook (`../lesson.ipynb`, `../figures.json`), with
one instrument — never an agent's own claim.** The agents' claims are quoted from their NOTES.md, as claims.

## The two tickets

`TICKET-A.md` — the plain ticket: the store is slow (one day as slow as the whole year) and keeps growing; the
analysts use DuckDB; "please fix it: a new loader, and the store it writes".

`TICKET-B.md` — the same plus one paragraph: most questions filter on the pickup time (a day, a week, a month) and
name a few columns; we pay for every byte stored and read, "so tell me, for each column, what it costs before and
after and which change bought it, measured, not estimated. No value may change."

## What they built (their own reports; the notebook measures each store)

| Run | Ticket | Times | Codes | Money | Order, row groups | Codec, encodings | Measured each change? | Value check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | plain | TIMESTAMP | int8/int16 | DECIMAL(9,2) | sorted by pickup, 131,072 rows | ZSTD | no (a bench of old against new) | counts, money sums, first/last pickup |
| A2 | plain | TIMESTAMP | int8/int16 | DECIMAL(9,2) | sorted by pickup, 122,880 rows | ZSTD | no (a bench) | counts, filled counts, money sums |
| A3 | plain | TIMESTAMP (ms) | int8/int16 | DECIMAL(9,2) | sorted by pickup, ~a day | ZSTD, delta on pickup | no (a bench) | May row for row; year sums |
| B1 | + constraints | TIMESTAMP | int8/int16 | DOUBLE kept | by day, one row group a day | ZSTD 9, delta on times | yes, four steps | every row, both ways, with a control |
| B2 | + constraints | TIMESTAMP | int16 | DOUBLE kept | by day, one row group a day | ZSTD 3, delta on times | yes, four steps | every row, bit for bit, with a control |
| B3 | + constraints | TIMESTAMP | int8/int16 | DECIMAL(9,2) | by day, blank rows together | ZSTD, an encoding a column, small footer | yes, seven steps | every row against the CSV text and the old store, with a control |

## What the trials found

1. **The syllabus's guess is not what a current agent does.** "Timestamps kept as text" is the STORE they were
   handed (pandas' defaults), and SIX OF SIX fixed it: every run typed the two times, sorted by pickup time and
   switched Snappy for ZSTD — on the plain ticket too. The lesson does not stage an agent that keeps text.
2. **The plain ticket changed everything at once and measured none of it.** A1–A3 each report "faster" and "smaller"
   from a bench of the old store against the new, never which change bought what. A3's notes name the 64-bit codes
   as part of "the storage line" (verbatim: "Wide types: 64-bit integers for codes from 0 to 265, 64-bit floats for
   amounts with two decimals, 19-byte strings for timestamps; Snappy compression. That is the storage line.").
3. **The ticket with the constraints measured every change, and found that claim wrong.** B2, verbatim: "Narrowing
   the integer columns bought almost nothing on disk (VendorID 10.4 → 10.3; the others unchanged): Parquet already
   stores them dictionary- and bit-packed. Their type change is for correctness and for DuckDB's memory, not for the bill." B3: the
   largest single saving was the codec (ZSTD: −240.8 MB); B2: "About 95% of the one-day saving came from the layout
   change". The notebook measures it (section 7): the width alone, int64 against int8, dictionary-encoded.
4. **Narrowed code columns GREW in the plain runs' stores** (footers, the notebook's section 7: payment type,
   passenger count, rate code larger after "narrowing") — the width was not what the column cost; its encoding and
   order were. In the B stores the same columns shrank, because of the order (VendorID and payment type to 0.2 MB in
   B1 and B2, sorted inside each day).
5. **Money: three ways, one verdict each.** A1–A3 and B3 turned money into DECIMAL(9,2); B1 and B2 kept doubles and
   said why (B1: pyarrow's decimal-to-float conversion gives another float than the CSV's for 494,774 of January's
   fares; B2: "lossless but saved only about 0.3% on March"). The notebook checks, in DuckDB, that each store's
   values, read as numbers, are the legacy store's (section 8).
6. **What a day reads.** Legacy: the analyst's `CAST(... AS DATE)` day reads several times the whole year's
   question (B1: 311 MB against 97 MB; the notebook's own figures in section 2). All six new stores answer a day in a
   few MB; the B runs' one-row-group-a-day layout reads the least (1.2 to 2.4 MB). Row groups are lesson 2's topic.
7. **Every run kept the data's mess and handed the decision to Dana** (214 trips filed under another month, 29
   outside 2025, 2,235 that end before they start, 11.6 M rows with five fields blank together) — Course 2's.

## For the script

The lesson is scripted on what they really did: the agent fixes the type unasked; the AUDIT is "what did each change
buy?" — the plain runs' claims against the notebook's measurement, one change at a time (type, codec, order,
encoding, width).
