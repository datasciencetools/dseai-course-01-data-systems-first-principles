# DSEAI · Course 1 · Lesson 4 — Sort order is a decision — the audit checklist (as used in the lesson)

For any re-layout an agent proposes to "make the queries read less":

1. **The workload first.** Which queries hit the table, their filters AS PEOPLE WRITE THEM, how often each runs.
   Did the agent ask? (Trials: told nothing of the counts, 0 of 3 asked.)
2. **Every query, before and after, measured** — on today's table and on the candidate, with the same reader. Not only
   the queries the agent rewrote.
3. **Runs × bytes.** Price a day of the workload on each. (As delivered: 20.41 GB a
   day; the rare airport page was 91.3 %.)
4. **Name the loser, if there is one.** Every query that reads MORE on the candidate, by its factor (week → zone: the
   dashboard × 2.3; day folders with Sam's dashboard unchanged:
   × 6.9 to × 7.0). A
   choice without its loser named — or its absence measured — is not a choice.
5. **The layout and its queries are one change.** If the agent rewrote a query (filter on a folder's date), run the
   OLD query on the new layout too: it is the one people will keep running. And run the agent's own query as well:
   run A1's own dashboard reads 1.4 MB, Sam's 9.8 MB, on the
   same table.
6. **Same rows, same values.** Row count and column sums against today's table — a rewrite must not drop or alter a row.
7. **The file's size.** A sort can grow it (zone order: +31.1 %: each row group's
   timestamps spread over weeks, nearly all distinct).
8. **The footer explains it.** For each query on each candidate, the groups predicted from min/max = the groups read.

The record: [TRIALS.md](TRIALS.md) · the messages: [tickets/](tickets/) · what they wrote: [what-they-did/](what-they-did/)
