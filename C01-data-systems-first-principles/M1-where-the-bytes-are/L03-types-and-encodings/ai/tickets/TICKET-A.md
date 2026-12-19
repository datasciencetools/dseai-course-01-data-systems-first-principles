> DSEAI · Course 1 · Lesson 3 — Types and encodings · ai/tickets/TICKET-A.md (verbatim; the trial machine's paths replaced)

**Ticket OPS-431 — the trips store is slow, and it keeps growing**

From: Dana (operations lead)

Our analysts query the 2025 trips from this store, one Parquet file a month:

    /work/trial/legacy/store/

It is written by this loader, which runs when the meter vendor's monthly CSV lands:

    /work/trial/legacy/load.py

Analysts say a question about one day takes about as long as a question about the whole year, and the storage line
on our bill keeps growing. The analysts use DuckDB.

Please fix it: a new loader, and the store it writes, in your folder.
