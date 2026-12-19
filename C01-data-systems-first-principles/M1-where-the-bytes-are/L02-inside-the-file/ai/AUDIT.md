# DSEAI · Course 1 · Lesson 2 — Inside the file — the audit checklist (as used in the lesson)

For any snippet or system that answers "one day" (or any range) of a Parquet table:

1. **Who filters?** The reader (`filters=`, a SQL `WHERE` the engine pushes down) or pandas after everything was
   read? Measure the bytes both ways. (Trials: the plain message, 3 of 3 handed the filter to the reader.)
2. **Read the footers BEFORE the query.** For the filter's column, each row group's min and max. Which groups can the
   day possibly be in? (Trials: plain message, 0 of 3 mention a footer, a row group or a statistic in their notes
   or code; with the two sentences, 3 of 3 read the footers.)
3. **Opened vs holding.** Measure which groups the reader really opens (a group is touched when any byte of its
   chunk is returned) and count, in each, the rows of that day. A group opened that holds none of the day has a
   range that is too wide: find the row that widens it.
4. **Check the numbers the agent states.** One agent wrote "twenty-nine trips have nonsense dates such as 2007, 2008
   or 2009"; 8 do (29 is the count outside 2025:
   21 of those are New Year's Eve 2024 in January's file).
5. **Read the notes for cost, not only for result.** "Only the rows for that day" is true of what pandas keeps; the
   reader (pyarrow) decoded the pickup times of 6 row groups
   (6,291,456 rows) to keep 88,185.
6. **A day ends before the next midnight.** `<`, never `<=`.
7. **The fix belongs where the file is written** — a snippet cannot repair a file it may only read. A proposed
   rewrite: does it keep every row (quarantine, not delete)? Does a 3-columns-of-20 copy serve only those three?
   If a price is named ("the sorted files are larger"), did two things change at once — the order AND the row-group
   size? Write the same rows each way, one change at a time, before naming the cause.
8. **Prove it twice:** from the footer (the groups predicted) and from the bytes (the groups touched).

The record: [TRIALS.md](TRIALS.md) · the messages: [tickets/](tickets/) · what they wrote: [what-they-did/](what-they-did/)
