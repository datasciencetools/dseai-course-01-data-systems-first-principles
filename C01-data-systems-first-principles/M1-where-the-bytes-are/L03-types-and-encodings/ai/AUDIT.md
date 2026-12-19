# DSEAI · Course 1 · Lesson 3 — Types and encodings — the audit checklist (as used in the lesson)

For any new loader and store an agent writes to "make the store smaller and faster":

1. **Types, from the footer.** Is every time a timestamp, every money column what you chose (decimal or float, on
   purpose), every code an integer? (Trials: 6 of 6 typed the times.)
2. **The analysts' question, as THEY write it** (one day with a cast), measured on the old store and the new one —
   and the whole year's question beside it. (Old: one day 342.2 MB, the median of ten runs
   at DuckDB's default of all 16 threads — fewer threads read less, more than the year at every
   count measured; the year 74.6 MB.)
3. **Every claimed saving, measured alone.** For each change the notes credit (narrower integers, decimals, ZSTD, a
   sort), rebuild with that change ONLY and read each column's size in the footers. (Trials: two plain runs counted
   the 64-bit codes among the reasons the store was large; alone, int64 → int8 took the payment type from
   8.21 MB to 8.17 MB, and in the plain runs' sorted stores that
   column GREW, 8.01 MB → 10.75 MB (A1),
   10.70 MB (A2) and 11.27 MB (A3).)
4. **What a change cost elsewhere.** A sort by pickup time made one day cheap — and grew the fare
   (59.0 MB → 67.2 MB) and the payment type (5.1 MB →
   11.1 MB) on the ladder. Find the cause before you name it: here the sort spread each
   month's blank rows through every row group — the payment type lost most of its long runs, the fare's median row
   group holds three times as many distinct values (2,780 →
   8,460; the lesson's notebook, section 13.2).
5. **No value changed — proven.** Every column of every store against the old one (order-free sums of each column's
   hashed values), money read back the way the analysts read it. (Trials: none of the 20 columns
   differs in any of the six stores.)
6. **The schema is stated and enforced.** A file that does not fit is refused, not guessed into another type.
7. **The notes say how each number was measured** — tool, store, query — or the number is a claim.

The record: [TRIALS.md](TRIALS.md) · the tickets: [tickets/](tickets/) · the legacy loader:
[starting-point/legacy/](starting-point/legacy/) · what they wrote: [what-they-did/](what-they-did/)
