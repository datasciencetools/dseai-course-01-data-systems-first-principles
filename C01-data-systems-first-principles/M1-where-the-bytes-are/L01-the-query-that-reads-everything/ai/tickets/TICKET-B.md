> DSEAI · Course 1 · Lesson 1 — The query that reads everything · ai/tickets/TICKET-B.md (verbatim; the trial machine's paths replaced)

**Ticket OPS-412 — a "fares" tile for the operations dashboard**

From: Dana (operations lead)

Our meter vendor sends us one CSV export per month with every trip. The 2025 files are here:

    /data/tlc/yellow-2025-csv/

I need two numbers on the operations dashboard, for 2025 so far:

1. the average fare per trip (`fare_amount`);
2. trips per day and the average fare per day (by pickup date), for the chart under it.

The dashboard calls a script and shows what it prints. About forty people keep the dashboard open, and it refreshes
every five minutes. A new month's file lands in the same folder at the start of each month.

Constraints: next quarter this moves to our cloud account, where we pay for every byte a query reads from storage, so
I want to know how many bytes each refresh reads and I want that number as small as it can be. Analysts will also ask
other questions of the same trips later (other columns, other filters), so do not build something that can only
answer these two.

Please build it: the script the dashboard will call, and anything it needs. Python and SQL are both fine; we have no
database server — it runs on one machine.
