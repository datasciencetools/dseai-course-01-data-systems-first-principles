> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · ai/tickets/TICKET-B.md (verbatim; the trial machine's paths replaced)

**Message from Sam (analyst)**

Hi — our 2025 taxi trips table is one Parquet file here (48.7 million trips, 20 columns, as the data arrived):

    /work/trial/table/trips.parquet

Two queries hit it all day:

1. The dashboard: for one day — say 4 July 2025, by pickup time (`tpep_pickup_datetime`) — the number of trips and the
   average tip (`tip_amount`) for each payment type (`payment_type`). People pick any day of the year.
2. The airport page: for JFK pickups (`PULocationID = 132`), over the whole year, the number of trips and the average
   `total_amount` for each month.

Both feel slower than they should. Can you rewrite the table so these queries read less? Put the new table in your
folder, and give me the two queries to run on it. I mostly use pandas.

Two things. Next quarter this table moves to storage that bills us for every byte a query reads: for EACH of the two
queries, measure the bytes it reads on the table as it is now and on your new table, and tell me both numbers. And we
can keep only ONE copy of the table; the dashboard runs about 500 times a day, the airport page about 50 times a day.
Thanks!
