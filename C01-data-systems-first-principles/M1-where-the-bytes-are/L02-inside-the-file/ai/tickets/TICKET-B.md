> DSEAI · Course 1 · Lesson 2 — Inside the file · ai/tickets/TICKET-B.md (verbatim; the trial machine's paths replaced)

**Message from Sam (analyst)**

Hi — our 2025 trips are in the TLC's monthly Parquet files here:

    /data/tlc/yellow-2025/

Can you give me a short Python snippet I can paste into my notebook and rerun: for one day — say 4 July 2025, by
pickup time (`tpep_pickup_datetime`) — the number of trips and the average tip (`tip_amount`) for each payment type
(`payment_type`)? I'll rerun it for other days. I mostly use pandas.

Two things. Next quarter these files move to cloud storage that bills us for every byte a query reads, so tell me
how many bytes your snippet reads for one day, and make that number as small as you can. And I will run it for
hundreds of different single days, so it has to stay small for any day, not just this one. Thanks!
