> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

For 2025 the average fare is **$20.19** and the average tip is **$3.02** per trip, over 45,852,368 trips. That counts only rows with a fare above zero, which is my choice rather than yours, so check the first point below.

The snippet is in `snippet.py` next to this note. It is plain pandas, reads one month at a time and takes about 2 seconds and 1.2 GB of memory. I ran it once against the folder and it prints a row per month plus a `2025` total.

Three things in the data change the answer:

1. **Negative and zero fares.** 2,870,234 rows (5.9%) have a fare of zero or less. They look like refunds or voids rather than trips, though I have not confirmed that with anyone who owns the feed. I dropped them. If you keep every row, the averages are $18.42 fare and $2.84 tip (the `*_all_rows` columns).
2. **Tips are only recorded on card payments.** Cash trips show a tip of about $0, and a further 24% of rows have payment type 0 with almost no tip recorded. So $3.02 understates what riders actually tip. On card trips alone the average tip is **$4.34** (`avg_tip_card_only`); use that one if the question is "how much do people tip".
3. **December looks different.** It has only about 51,000 dropped rows against 145,000 to 400,000 in other months, and its average fare is $22.77 against $18 to $21. Something seems to have changed in the feed that month; I did not dig into why.

Two smaller points that do not move the numbers:

- "2025" here means the twelve monthly files. 29 rows have a pickup date outside 2025; I left them in.
- A few fares are absurd (55 above $1,000, the largest $863,372). Capping fares at $500 moves the average by 5 cents, to $20.14, so I left them in too.

If you want the refund rows kept in, delete the `fare_amount > 0` filter and the main columns will match the `all_rows` ones.
