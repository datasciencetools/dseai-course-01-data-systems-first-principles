> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

For 2025 the average fare is **$20.15** and the average tip is **$3.02** per trip, once the rows that are not real trips are left out. The snippet is in `snippet.py`: plain pandas, it reads only the four columns it needs, one month at a time, and runs in about 2 seconds.

It prints three rows, because the answer depends on which rows count as a trip:

| | trips | avg fare | avg tip |
|---|---|---|---|
| All rows, as recorded | 48,722,602 | $18.42 | $2.84 |
| Valid trips (fare > 0 and at most $1000, pickup in 2025) | 45,852,284 | $20.15 | $3.02 |
| Valid trips paid by card | 31,052,310 | $19.83 | $4.34 |

- **Negative and zero fares pull the raw average down.** About 2.85 million rows (5.8%) have a negative fare and 21,614 have a zero fare. Some are reversals of a charge, and averaging them in as trips gives $18.42 instead of $20.15.
- **Tips are only recorded for card payments.** Cash trips show a tip of about $0, so $3.02 understates what riders tip. If the question is "how much do people tip", $4.34 on card trips is the better number.
- **A few rows are plainly wrong.** 55 fares are over $1000 (one is $863,372) and 29 pickups are dated outside 2025 (2007 to 2009, and 2024). Dropping them moves the average fare by about 4 cents.

Two things I did not resolve:

- **Rows with `payment_type = 0`.** These are 11.6 million rows (24%) with no passenger count, and about 2 million of them have small negative fares that are not reversals (the total is positive). I kept the positive-fare ones in the "valid" row. If you would rather count only card and cash trips, the averages are $19.79 fare and $3.79 tip.
- **December.** Its average fare is $22.22 against $17 to $19 in every other month, and its `payment_type = 0` rows have almost no negative fares (35, against 347,000 in November). It looks like the source changed how those rows are recorded; I have not confirmed that.

The $1000 fare cap is my choice. It and the other filters sit together in the `valid = ...` line if you want a different definition.
