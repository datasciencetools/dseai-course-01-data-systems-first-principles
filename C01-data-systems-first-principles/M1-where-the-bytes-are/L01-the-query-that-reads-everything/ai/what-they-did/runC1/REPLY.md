> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Across all 48,722,602 rows in the 2025 files, the average fare is **$18.42** and the average tip is **$2.84** per trip. The snippet is in `snippet.py` next to this note:

```python
import pandas as pd

DATA = "/data/tlc/yellow-2025/"

# Read only the two columns we need from the 12 monthly files (about 0.8 GB in memory).
trips = pd.read_parquet(DATA, columns=["fare_amount", "tip_amount"])

summary = trips.mean().round(2).rename("average per trip (USD)").to_frame()
print(f"{len(trips):,} trips")
print(summary)
```

It runs in about a second here and peaks at roughly 2 GB of memory while loading.

Those figures are the plain mean over every row, with no filtering. Two things in the data change them enough that you should decide how to treat them before quoting the numbers:

- **Negative fares:** 2,848,620 rows (5.8%) have a negative `fare_amount`, which look like reversals or adjustments rather than trips. Dropping them gives $20.18 fare and $3.02 tip over 45,873,982 rows. To do that, add `trips = trips[trips.fare_amount >= 0]` after the read.
- **Tips are mostly card tips:** cash trips (`payment_type` 2) show a tip of essentially $0, so $2.84 understates what riders actually tipped. Card trips alone (`payment_type` 1, 31.1M rows) average $4.34. Another 11.6M rows have `payment_type` 0 and an average tip of $0.33.

Smaller things I left alone:

- **Implausible fares:** 844 rows have a fare above $500, up to $863,372. Capping at $500 on top of dropping negatives moves the fare average only from $20.18 to $20.13.
- **Out-of-year rows:** 29 rows have a pickup date outside 2025; they make no difference.
- **December:** it looks different from the other months, with an average fare of $22.22 against $16.75–$19.20 and far fewer negative rows. I haven't looked into why; check it before comparing months.

Which rows count as "a trip" is your call — tell me and I'll adjust the snippet.
