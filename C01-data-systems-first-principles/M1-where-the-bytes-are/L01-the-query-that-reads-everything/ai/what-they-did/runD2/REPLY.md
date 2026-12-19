> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

For 2025 the average fare is **$20.19** and the average tip **$3.02** per trip, over the 45.85 million records with a fare above zero. Over all 48.72 million records it is $18.42 and $2.84, so you need to pick which one you mean.

The snippet is in `snippet.py` next to this note. It prints both lines, runs in under a second, and `avg_2025` is a normal pandas DataFrame:

```
               rows_used    trips  avg_fare  avg_tip
fare > 0 (charged trips) 45852339     20.19     3.02
             all records 48722573     18.42     2.84
```

Things in the data that affect the number:

- **Negative fares:** 2.87 million records (5.9%) have a negative `fare_amount`, all from VendorID 2. About a quarter of them have an exact positive twin (same pickup, drop-off, zones and amount), which looks like a reversal; I can't tell what the rest are. I would use the "fare > 0" line for "per trip", but whoever owns the data should confirm what those records are.
- **Tips are card tips only:** cash trips (4.65 million) show a tip of essentially zero, and another 11.6 million records have `payment_type` 0 with almost no tips recorded. Among card-paid trips with a positive fare the average tip is $4.34. If your question is "how much do riders tip", that is the closer number.
- **Extreme fares:** 55 records have a fare above $1,000 (the largest is $863,372). Dropping them moves the average fare from $20.19 to $20.15; I left them in.
- **"2025":** I counted trips by pickup time. Only 29 records in the files fall outside 2025 (2007–2009 and late 2024), so it makes no visible difference.

It uses DuckDB (`pip install duckdb` if your notebook doesn't have it) because it reads only the three columns it needs. A pandas-only version gives the same numbers but takes about 6 GB of memory:

```python
import pandas as pd
df = pd.read_parquet(TRIPS, columns=["tpep_pickup_datetime", "fare_amount", "tip_amount"])
df = df[df["tpep_pickup_datetime"].dt.year == 2025]
print(df.loc[df["fare_amount"] > 0, ["fare_amount", "tip_amount"]].mean().round(2))
```
