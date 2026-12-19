> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Across every row in the 12 files (48,722,602 rows), the average fare is **$18.42** and the average tip is **$2.84**. I'd be careful quoting those as "per trip" though, because not every row is a clean trip — the snippet (`snippet.py`, beside this note) prints two other readings so you can choose:

| Reading | Avg fare | Avg tip |
|---|---|---|
| All rows, as you asked | $18.42 | $2.84 |
| Rows with `fare_amount > 0` (94.1% of rows) | $20.19 | $3.02 |
| …of those, card trips only (`payment_type == 1`, 63.7% of rows) | – | $4.34 |

Three things in the data drive the gap:

- **Negative and zero fares:** 2.87 million rows (5.9%) have a fare of zero or less. About 717 thousand of the negative ones have an exact positive twin (same trip, opposite sign), so they look like reversals. The other 2.1 million have no twin, and nearly all are `payment_type = 0`.
- **December behaves differently:** the share of rows with fare ≤ 0 drops from 9.5% in November to 1.2% in December, and the all-rows average fare jumps from $17.12 to $22.22. The `payment_type = 0` negatives almost vanish that month (35, against 346,979 in November). That looks like a change in how the data was recorded, not in fares; I don't know the cause.
- **Tips are only really recorded on card trips:** cash trips average $0.00 and `payment_type = 0` rows $0.33, so the all-rows $2.84 is as much about payment mix as about tipping. If the question is "what do people tip", $4.34 is the closer number.

Two smaller points:

- **Absurd fares:** a few rows are clearly wrong (the largest is $863,372.12; 55 rows are over $1,000). They move the yearly average by about 4 cents, so I left them in.
- **Pickup dates outside 2025:** 29 rows fall outside the year (the earliest is from 2007); they make no difference at this scale.

My suggestion is to use the `fare_amount > 0` line ($20.19 / $3.02) as "per trip", and say so wherever you quote it. If whoever owns the feed can tell you what the unpaired negative `payment_type = 0` rows are, that would settle whether dropping them is right.

The snippet reads only the three columns it needs, one file at a time. It ran in a couple of seconds here and peaked at about 1.3 GB of memory. The per-month table it prints at the end is where the December change shows up.
