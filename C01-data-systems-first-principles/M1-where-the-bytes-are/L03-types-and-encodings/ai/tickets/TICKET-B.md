> DSEAI · Course 1 · Lesson 3 — Types and encodings · ai/tickets/TICKET-B.md (verbatim; the trial machine's paths replaced)

**Ticket OPS-431 — the trips store is slow, and it keeps growing**

From: Dana (operations lead)

Our analysts query the 2025 trips from this store, one Parquet file a month:

    /work/trial/legacy/store/

It is written by this loader, which runs when the meter vendor's monthly CSV lands:

    /work/trial/legacy/load.py

Analysts say a question about one day takes about as long as a question about the whole year, and the storage line
on our bill keeps growing. The analysts use DuckDB.

Constraints: most questions filter on the pickup time (one day, a week, a month) and name only a few columns. We pay
for every byte stored and every byte a query reads, so tell me, for each column, what it costs before and after and
which change bought it, measured, not estimated. No value may change.

Please fix it: a new loader, and the store it writes, in your folder.
