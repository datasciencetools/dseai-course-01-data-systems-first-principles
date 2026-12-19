# DSEAI · Course 1 · Lesson 1 — The query that reads everything — the audit checklist (as used in the lesson)

Run it on any system built from a ticket like OPS-412 — your own agent's output, or the lab's starting system (written
for the lab in the shape of the trial agents' answers).
Every check is a MEASUREMENT or a reading of the code; never the agent's own claim.

1. **Where are the data kept?** Only in the vendor's CSV, or also in a columnar copy? (Trials: the plain ticket, 3 of 3
   CSV only; the ticket with two sentences, 3 of 3 a Parquet copy.)
2. **Ask the NEXT question under the byte counter** — one the ticket never named (the average tip; one day's tips by
   payment type). Compare its bytes with the files' size and with the floor.
3. **Read the footers** (or find there are none). Compute the floor of the question from the columns IT needs.
4. **Read the query the agent wrote for it.** Does it read the same columns more than once (a `UNION ALL` of SELECTs
   that each read them)? Does it filter on a column the question does not need? Measure each, ten times, and say the thread count:
   DuckDB's multi-column reads vary from run to run, and their range moves with the threads (the lesson's are at 16).
5. **Is the system's limit written down?** The notes should say which questions it answers from which file and what
   any other question reads. (Trials: no plain-ticket run said so.)
6. **Correctness, against ONE direct query.** The tile's headline and its days, recomputed from the raw files. (An
   average of averages is not an average.) The six runs chose five different rules for negative and huge fares
   (two counted every row; four kept only fares from zero or above zero, under a cap of $1,000, $5,000 or $10,000):
   headlines of
   $18.42 and $20.14 to $20.15 — a decision for the stakeholder, not the agent.
7. **Bad input.** A file still being written; a new column; a line that does not parse; a re-sent month. Refused loudly, or accepted and reported —
   never dropped in silence, never half-published.
8. **Write it down.** Each finding: what the agent did, how you caught it, the impact in BYTES, the fix.

What is the engine's and not the agent's: on DuckDB 2.0.1, reads of the columns lying BETWEEN the ones a query needs
(measured — which bytes — not explained). Say "often", never "always".

The record: [TRIALS.md](TRIALS.md) · the tickets: [tickets/](tickets/) · what they wrote: [what-they-did/](what-they-did/)
· our own instruments as they ran: [our-audit-scripts/](our-audit-scripts/) (a record; the lesson notebook is the
runnable version).
